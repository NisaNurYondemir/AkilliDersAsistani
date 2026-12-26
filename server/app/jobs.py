"""Arka plan işleri: test, özet, kart, harita, açık uçlu soru ve plan günü hazırlanırken öğrenci çalışmaya devam eder."""

import logging
import threading
from typing import Literal

import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ValidationError

from . import flashcards as cards_mod
from . import main, routes2
from .auth import User, get_current_user
from .config import Settings, get_settings
from .db import connect, get_conn
from .llm import LLMError
from .usage import usage

log = logging.getLogger(__name__)
router = APIRouter()

Kind = Literal["test", "ozet", "kart", "harita", "acik", "gun"]
MAX_WAITING = 5
_slots = threading.Semaphore(3)  # Gemini'nin dakika sınırı için aynı anda en çok üç iş


class CardParams(BaseModel):
    topic_ids: list[str] | None = None


class DayParams(BaseModel):
    day_id: str
    length: routes2.Length | None = None  # verilirse hazır günün notu bu uzunlukta yeniden yazılır


PARAMS: dict[str, type[BaseModel]] = {
    "test": main.NewQuiz,
    "ozet": routes2.NewSummary,
    "kart": CardParams,
    "harita": routes2.MapParams,
    "acik": routes2.NewOpenQuestion,
    "gun": DayParams,
}


def _execute(kind: str, course_id: str, params: dict, user: User, conn: psycopg.Connection) -> dict:
    body = PARAMS[kind](**params)
    if kind == "test":
        return {"quiz_id": main.create_quiz(course_id, body, user, conn)["id"]}
    if kind == "ozet":
        return {"summary_id": routes2.create_summary(course_id, body, user, conn)["id"]}
    if kind == "kart":
        topic_ids = [routes2._uuid(t, "Geçersiz konu seçimi.") for t in body.topic_ids] if body.topic_ids else None
        return {"added": cards_mod.generate_for_topics(conn, course_id, user.id, topic_ids)}
    if kind == "harita":
        routes2.make_concept_map(course_id, body, user, conn)
        return {}
    if kind == "acik":
        return {"question_id": routes2.create_open_question(course_id, body, user, conn)["id"]}
    routes2.prepare_day(course_id, body.day_id, body.length, user, conn)
    return {"day_id": body.day_id}


def run(database_url: str, job_id: str) -> None:
    with _slots, connect(database_url) as conn:
        job = conn.execute("select course_id::text as course_id, user_id::text as user_id, kind, params from jobs where id = %s", (job_id,)).fetchone()
        if job is None:
            return  # ders bu arada silindi
        result, error = None, None
        try:
            result = _execute(job["kind"], job["course_id"], job["params"], User(id=job["user_id"], email=None), conn)
        except HTTPException as e:
            error = str(e.detail)
        except (LLMError, ValueError) as e:
            error = str(e)
        except Exception:
            log.exception("Arka plan işi başarısız: %s", job_id)
            error = "Hazırlanırken bir hata oluştu. Tekrar deneyin."
        conn.execute(
            "update jobs set status = %s, result = %s, error = %s where id = %s",
            ("hata" if error else "hazir", Jsonb(result) if result is not None else None, error, job_id),
        )


COLS = "j.id, j.course_id, c.name as course_name, j.kind, j.params, j.status, j.result, j.error, j.created_at"


def _get(conn: psycopg.Connection, job_id: str, user_id: str) -> dict:
    row = conn.execute(f"select {COLS} from jobs j join courses c on c.id = j.course_id where j.id::text = %s and j.user_id = %s", (job_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "İş bulunamadı.")
    return row


class NewJob(BaseModel):
    kind: Kind
    params: dict = {}


@router.post("/courses/{course_id}/jobs", status_code=202)
def create_job(
    course_id: str,
    body: NewJob,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    main._own_course(conn, course_id, user.id)
    try:
        params = PARAMS[body.kind](**body.params).model_dump(mode="json")
    except ValidationError:
        raise HTTPException(400, "Geçersiz seçim.")
    # Aynı iş zaten sürüyorsa ikincisi başlamaz (çift tıklama hak harcamasın).
    same = conn.execute(
        "select id::text as id from jobs where user_id = %s and course_id = %s and kind = %s and params = %s and status = 'suruyor'",
        (user.id, course_id, body.kind, Jsonb(params)),
    ).fetchone()
    if same:
        return _get(conn, same["id"], user.id)
    waiting = conn.execute("select count(*) as n from jobs where user_id = %s and status = 'suruyor'", (user.id,)).fetchone()["n"]
    if waiting >= MAX_WAITING:
        raise HTTPException(429, "Aynı anda en çok 5 şey hazırlanabilir. Birinin bitmesini bekle.")
    job_id = conn.execute(
        "insert into jobs (course_id, user_id, kind, params) values (%s, %s, %s, %s) returning id::text as id",
        (course_id, user.id, body.kind, Jsonb(params)),
    ).fetchone()["id"]
    background.add_task(run, settings.database_url, job_id)
    return _get(conn, job_id, user.id)


@router.get("/jobs")
def list_jobs(user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    jobs = conn.execute(
        f"select {COLS} from jobs j join courses c on c.id = j.course_id "
        "where j.user_id = %s and not j.dismissed and j.created_at > now() - interval '1 day' order by j.created_at desc limit 20",
        (user.id,),
    ).fetchall()
    return {"jobs": jobs, "usage": usage(conn, user.id)}


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_job(
    job_id: str,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    row = conn.execute(
        "update jobs set status = 'suruyor', error = null where id::text = %s and user_id = %s and status = 'hata' returning id::text as id", (job_id, user.id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Yeniden denenecek iş bulunamadı.")
    background.add_task(run, settings.database_url, row["id"])
    return _get(conn, row["id"], user.id)


@router.post("/jobs/{job_id}/dismiss")
def dismiss_job(job_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    conn.execute("update jobs set dismissed = true where id::text = %s and user_id = %s and status <> 'suruyor'", (job_id, user.id))
    return {"dismissed": True}
