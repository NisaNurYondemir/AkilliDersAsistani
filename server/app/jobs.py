"""Arka plan işleri: test, özet, kart, harita, açık uçlu soru ve plan günü hazırlanırken öğrenci çalışmaya devam eder."""

import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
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


def _execute(kind: str, course_id: str, params: dict, user: User, conn: psycopg.Connection, auto: bool = False) -> dict:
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
    routes2.prepare_day(course_id, body.day_id, body.length, user, conn, auto)
    return {"day_id": body.day_id}


# --- Çalıştırma ---------------------------------------------------------------
# İşi yapan sunucu BEAT_SECONDS'ta bir yaşam belirtisi yazar. Sunucu kapanır ya da yeni sürüm yayınlanırsa belirti
# kesilir ve iş başka bir sunucuda kendiliğinden yeniden başlar; öğrenci sonsuza kadar beklemez.

BEAT_SECONDS = 30
STALE_SECONDS = 100
MAX_TRIES = 2

_running: set[str] = set()
_running_lock = threading.Lock()


def _beat(database_url: str) -> None:
    while True:
        time.sleep(BEAT_SECONDS)
        with _running_lock:
            ids = list(_running)
            if not ids:
                _beat.alive = False
                return
        try:
            with connect(database_url) as conn:
                conn.execute("update jobs set beat_at = now() where id = any(%s::uuid[])", (ids,))
        except psycopg.Error:
            log.warning("Yaşam belirtisi yazılamadı")


_beat.alive = False


@contextmanager
def _alive(database_url: str, job_id: str) -> Iterator[None]:
    with _running_lock:
        _running.add(job_id)
        if not _beat.alive:
            _beat.alive = True
            threading.Thread(target=_beat, args=(database_url,), daemon=True, name="yasam").start()
    try:
        yield
    finally:
        with _running_lock:
            _running.discard(job_id)


def _finish(database_url: str, job_id: str, result: dict | None, error: str | None) -> None:
    """Sonucu ayrı bağlantıyla yazar: uzun işte asıl bağlantı kopmuş olabilir."""
    for wait in (1, 5, 0):
        try:
            with connect(database_url) as conn:
                conn.execute(
                    "update jobs set status = %s, result = %s, error = %s where id = %s",
                    ("hata" if error else "hazir", Jsonb(result) if result is not None else None, error, job_id),
                )
            return
        except psycopg.OperationalError:
            log.warning("İşin sonucu yazılamadı: %s", job_id)
            time.sleep(wait)


def run(database_url: str, job_id: str) -> None:
    with _alive(database_url, job_id), _slots:
        _run(database_url, job_id)


def _run(database_url: str, job_id: str) -> bool:
    result, error = None, None
    try:
        with connect(database_url) as conn:
            job = conn.execute(
                "update jobs set beat_at = now() where id = %s and status = 'suruyor' "
                "returning course_id::text as course_id, user_id::text as user_id, kind, params, auto",
                (job_id,),
            ).fetchone()
            if job is None:
                return False  # ders bu arada silindi
            result = _execute(job["kind"], job["course_id"], job["params"], User(id=job["user_id"], email=None), conn, job["auto"])
    except HTTPException as e:
        error = str(e.detail)
    except (LLMError, ValueError) as e:
        error = str(e)
    except Exception:
        log.exception("Arka plan işi başarısız: %s", job_id)
        error = "Hazırlanırken bir hata oluştu. Tekrar deneyin."
    _finish(database_url, job_id, result, error)
    return error is None


def run_auto(database_url: str, course_id: str, user_id: str, day_id: str) -> bool:
    """Plan gününü öğrenci istemeden hazırlar. Slot kullanmaz; öğrencinin kendi istekleri beklemez."""
    params = Jsonb(DayParams(day_id=day_id).model_dump(mode="json"))
    with connect(database_url) as conn:
        conn.execute("delete from jobs where course_id = %s and kind = 'gun' and params = %s and auto and status <> 'suruyor'", (course_id, params))
        job_id = conn.execute(
            "insert into jobs (course_id, user_id, kind, params, auto) values (%s, %s, 'gun', %s, true) returning id::text as id", (course_id, user_id, params)
        ).fetchone()["id"]
    with _alive(database_url, job_id):
        return _run(database_url, job_id)


def revive(conn: psycopg.Connection, database_url: str, user_id: str | None = None) -> None:
    """Sunucusu kapandığı için yarım kalan işleri yeniden başlatır; yine yarım kalanı hatayla bitirir."""
    with _running_lock:
        mine = list(_running)
    rows = conn.execute(
        "update jobs set tries = tries + 1, beat_at = now(), "
        "status = case when tries >= %(max)s then 'hata' else status end, "
        "error = case when tries >= %(max)s then 'Hazırlanırken yarım kaldı. Tekrar dene.' end "
        "where status = 'suruyor' and beat_at < now() - %(stale)s * interval '1 second' and (%(user)s::uuid is null or user_id = %(user)s::uuid) "
        "and not (id = any(%(mine)s::uuid[])) "
        "returning id::text as id, status",
        {"max": MAX_TRIES, "stale": STALE_SECONDS, "user": user_id, "mine": mine},
    ).fetchall()
    for r in rows:
        if r["status"] == "suruyor":
            log.warning("Yarım kalan iş yeniden başlatıldı: %s", r["id"])
            threading.Thread(target=run, args=(database_url, r["id"]), daemon=True).start()


COLS = "j.id, j.course_id, c.name as course_name, j.kind, j.params, j.status, j.result, j.error, j.auto, j.created_at"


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
        # Öğrenci artık bu işi bekliyor; bitince ona haber verilir.
        conn.execute("update jobs set auto = false where id = %s", (same["id"],))
        return _get(conn, same["id"], user.id)
    waiting = conn.execute("select count(*) as n from jobs where user_id = %s and status = 'suruyor' and not auto", (user.id,)).fetchone()["n"]
    if waiting >= MAX_WAITING:
        raise HTTPException(429, "Aynı anda en çok 5 şey hazırlanabilir. Birinin bitmesini bekle.")
    job_id = conn.execute(
        "insert into jobs (course_id, user_id, kind, params) values (%s, %s, %s, %s) returning id::text as id",
        (course_id, user.id, body.kind, Jsonb(params)),
    ).fetchone()["id"]
    background.add_task(run, settings.database_url, job_id)
    return _get(conn, job_id, user.id)


@router.get("/jobs")
def list_jobs(user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn), settings: Settings = Depends(get_settings)):
    revive(conn, settings.database_url, user.id)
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
        "update jobs set status = 'suruyor', error = null, beat_at = now(), tries = 0 where id::text = %s and user_id = %s and status = 'hata' returning id::text as id", (job_id, user.id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Yeniden denenecek iş bulunamadı.")
    background.add_task(run, settings.database_url, row["id"])
    return _get(conn, row["id"], user.id)


@router.post("/jobs/{job_id}/dismiss")
def dismiss_job(job_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    conn.execute("update jobs set dismissed = true where id::text = %s and user_id = %s and status <> 'suruyor'", (job_id, user.id))
    return {"dismissed": True}
