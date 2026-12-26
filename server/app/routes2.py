"""2. sürüm uç noktaları: çalışma takvimi, ilerleme paneli, özet ve kavram haritası, açık uçlu sorular,
çevrimdışı flashcard ve hatırlatmalar."""

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import flashcards as cards_mod
from . import open_questions as openq
from . import plan as plan_mod
from . import quiz as quiz_mod
from . import summary as summary_mod
from .auth import User, get_current_user
from .db import get_conn
from .llm import LLMError
from .main import _own_course, _topic_progress
from .usage import charge_ai

router = APIRouter()

DEFAULT_TZ = 180  # dakika; Türkiye UTC+3


def _uuid(value: str, message: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(404, message)


def _local_today(tz: int) -> date:
    return (datetime.now(timezone.utc) + timedelta(minutes=tz)).date()


def _llm(fn, *args):
    try:
        return fn(*args)
    except LLMError as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


# --- Çalışma takvimi -----------------------------------------------------


class ExamDate(BaseModel):
    exam_date: date | None


@router.put("/courses/{course_id}/exam-date")
def set_exam_date(course_id: str, body: ExamDate, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    conn.execute("update courses set exam_date = %s where id = %s", (body.exam_date, course_id))
    return {"exam_date": body.exam_date}


class PlanSettings(BaseModel):
    study_days: int = Field(ge=1, le=plan_mod.MAX_DAYS)   # çalışma + test günleri
    review_days: int = Field(ge=0, le=plan_mod.MAX_DAYS)  # sondaki tekrar günleri
    topic_days: int = Field(ge=1, le=plan_mod.MAX_DAYS)   # konuların bitmesi istenen gün sayısı
    topic_ids: list[str] | None = None                    # boşsa dersin bütün konuları


class PlanDay(BaseModel):
    date: date
    kind: Literal["calisma", "test", "tekrar", "bos"]
    topic_ids: list[str] = Field(default=[], max_length=200)
    done: bool = False


class PlanDays(BaseModel):
    days: list[PlanDay] = Field(min_length=1, max_length=plan_mod.MAX_DAYS)


@router.get("/courses/{course_id}/plan")
def get_plan(
    course_id: str,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    _own_course(conn, course_id, user.id)
    exam = conn.execute("select exam_date from courses where id = %s", (course_id,)).fetchone()["exam_date"]
    row = conn.execute("select settings, days from study_plans where course_id = %s", (course_id,)).fetchone()
    # Dosyası silinen konular plandan düşer.
    alive = {t["id"] for t in _topic_progress(conn, course_id, user.id)}
    days = [{**d, "topic_ids": [t for t in d["topic_ids"] if t in alive]} for d in row["days"]] if row else []
    return {
        "today": _local_today(tz).isoformat(),
        "exam_date": exam.isoformat() if exam else None,
        "settings": row["settings"] if row else None,
        "days": days,
    }


@router.post("/courses/{course_id}/plan", status_code=201)
def create_plan(
    course_id: str,
    body: PlanSettings,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    """Planı öğrencinin seçtiği gün sayılarıyla kurar; varsa eskisinin yerine geçer."""
    _own_course(conn, course_id, user.id)
    topics = [{"id": t["id"], "level": t["level"]} for t in _topic_progress(conn, course_id, user.id)]
    if body.topic_ids is not None:
        topics = [t for t in topics if t["id"] in set(body.topic_ids)]
    try:
        days = plan_mod.make_plan(_local_today(tz), body.study_days, body.review_days, body.topic_days, topics)
    except ValueError as e:
        raise HTTPException(400, str(e))
    conn.execute(
        "insert into study_plans (course_id, user_id, settings, days) values (%s, %s, %s, %s) "
        "on conflict (course_id) do update set settings = excluded.settings, days = excluded.days, created_at = now()",
        (course_id, user.id, Jsonb(body.model_dump(exclude={"topic_ids"})), Jsonb(days)),
    )
    return get_plan(course_id, tz, user, conn)


@router.put("/courses/{course_id}/plan/days")
def edit_plan(
    course_id: str,
    body: PlanDays,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    """Öğrencinin elle değiştirdiği günleri kaydeder."""
    _own_course(conn, course_id, user.id)
    if len({d.date for d in body.days}) != len(body.days):
        raise HTTPException(400, "Aynı gün planda iki kez olamaz.")
    days = [d.model_dump(mode="json") for d in sorted(body.days, key=lambda d: d.date)]
    row = conn.execute(
        "update study_plans set days = %s where course_id = %s returning course_id", (Jsonb(days), course_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Bu derste henüz plan yok.")
    return get_plan(course_id, tz, user, conn)


@router.delete("/courses/{course_id}/plan")
def delete_plan(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    conn.execute("delete from study_plans where course_id = %s", (course_id,))
    return {"deleted": True}


# --- İlerleme paneli -----------------------------------------------------


def _activity(conn: psycopg.Connection, user_id: str, tz: int, course_id: str | None = None) -> list[dict]:
    """Gün gün: test cevabı, doğru sayısı, açık uçlu cevap, kart tekrarı."""
    course_q = "and qz.course_id = %(course)s" if course_id else ""
    course_o = "and course_id = %(course)s" if course_id else ""
    course_r = "and course_id = %(course)s" if course_id else ""
    return conn.execute(
        f"""
        with olay as (
          select (qs.answered_at at time zone 'UTC' + %(tz)s * interval '1 minute')::date as d,
                 1 as soru, (qs.chosen_index = qs.correct_index)::int as dogru, 0 as acik, 0 as kart
          from questions qs join quizzes qz on qz.id = qs.quiz_id
          where qs.user_id = %(user)s and qs.answered_at is not null and not qs.flagged {course_q}
          union all
          select (answered_at at time zone 'UTC' + %(tz)s * interval '1 minute')::date, 0, 0, 1, 0
          from open_questions where user_id = %(user)s and answered_at is not null {course_o}
          union all
          select (created_at at time zone 'UTC' + %(tz)s * interval '1 minute')::date, 0, 0, 0, 1
          from reviews where user_id = %(user)s {course_r}
        )
        select d, sum(soru) as questions, sum(dogru) as correct, sum(acik) as open_answers, sum(kart) as cards
        from olay group by d order by d
        """,
        {"user": user_id, "tz": tz, "course": course_id},
    ).fetchall()


@router.get("/courses/{course_id}/stats")
def course_stats(
    course_id: str,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    _own_course(conn, course_id, user.id)
    today = _local_today(tz)
    # Çalışma serisi tüm derslerdeki etkinliğe göre sayılır.
    all_days = {r["d"] for r in _activity(conn, user.id, tz)}
    course_rows = {r["d"]: r for r in _activity(conn, user.id, tz, course_id)}

    def week(start: date) -> list[dict]:
        out = []
        for i in range(7):
            d = start + timedelta(days=i)
            r = course_rows.get(d)
            out.append(
                {
                    "date": d.isoformat(),
                    "questions": int(r["questions"]) if r else 0,
                    "correct": int(r["correct"]) if r else 0,
                    "open_answers": int(r["open_answers"]) if r else 0,
                    "cards": int(r["cards"]) if r else 0,
                }
            )
        return out

    this_week = week(today - timedelta(days=6))
    last_week = week(today - timedelta(days=13))

    def summary(days: list[dict]) -> dict:
        q = sum(d["questions"] for d in days)
        c = sum(d["correct"] for d in days)
        return {
            "questions": q,
            "correct": c,
            "accuracy": round(100 * c / q) if q else None,
            "open_answers": sum(d["open_answers"] for d in days),
            "cards": sum(d["cards"] for d in days),
            "active_days": sum(1 for d in days if d["questions"] or d["open_answers"] or d["cards"]),
        }

    return {
        "today": today.isoformat(),
        "streak": plan_mod.streak(all_days, today),
        "longest_streak": plan_mod.longest_streak(all_days),
        "studied_today": today in all_days,
        "days": this_week,
        "this_week": summary(this_week),
        "last_week": summary(last_week),
        "topics": _topic_progress(conn, course_id, user.id),
    }


# --- Özet ve kavram haritası ---------------------------------------------


def _own_document(conn: psycopg.Connection, doc_id: str, user_id: str) -> dict:
    _uuid(doc_id, "Dosya bulunamadı.")
    doc = conn.execute(
        "select id, course_id, file_name, page_count, status from documents where id = %s and user_id = %s", (doc_id, user_id)
    ).fetchone()
    if doc is None:
        raise HTTPException(404, "Dosya bulunamadı.")
    return doc


@router.get("/documents/{doc_id}/summary")
def get_summary(doc_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    doc = _own_document(conn, doc_id, user.id)
    row = conn.execute("select content, created_at from summaries where document_id = %s", (doc_id,)).fetchone()
    return {"document_id": doc_id, "course_id": str(doc["course_id"]), "file_name": doc["file_name"],
            "summary": row["content"] if row else None, "created_at": row["created_at"] if row else None}


@router.post("/documents/{doc_id}/summary")
def make_summary(doc_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    doc = _own_document(conn, doc_id, user.id)
    if doc["status"] != "hazir":
        raise HTTPException(409, "Dosya henüz işlenmedi.")
    charge_ai(conn, user.id)
    content = _llm(summary_mod.summarize_document, conn, doc_id, doc["file_name"], doc["page_count"])
    conn.execute(
        "insert into summaries (document_id, user_id, content) values (%s, %s, %s) "
        "on conflict (document_id) do update set content = excluded.content, created_at = now()",
        (doc_id, user.id, Jsonb(content)),
    )
    return get_summary(doc_id, user, conn)


@router.get("/courses/{course_id}/concept-map")
def get_concept_map(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    row = conn.execute("select content, created_at from concept_maps where course_id = %s", (course_id,)).fetchone()
    return {"map": row["content"] if row else None, "created_at": row["created_at"] if row else None}


@router.post("/courses/{course_id}/concept-map")
def make_concept_map(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    charge_ai(conn, user.id)
    content = _llm(summary_mod.build_concept_map, conn, course_id, user.id)
    conn.execute(
        "insert into concept_maps (course_id, user_id, content) values (%s, %s, %s) "
        "on conflict (course_id) do update set content = excluded.content, created_at = now()",
        (course_id, user.id, Jsonb(content)),
    )
    return get_concept_map(course_id, user, conn)


# --- Açık uçlu sorular ---------------------------------------------------


class NewOpenQuestion(BaseModel):
    topic_ids: list[str] | None = None


class OpenAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=4000)


OPEN_COLS = (
    "o.id, o.course_id, o.question, o.reference, o.key_points, o.answer, o.score, o.feedback, o.covered, o.missing, "
    "o.created_at, o.answered_at, o.topic_id, t.title as topic_title, c.page, c.document_id, c.content as excerpt, d.file_name"
)
OPEN_FROM = (
    "from open_questions o left join topics t on t.id = o.topic_id left join chunks c on c.id = o.chunk_id "
    "left join documents d on d.id = c.document_id"
)


def _open_view(r: dict) -> dict:
    answered = r["score"] is not None
    out = {
        "id": str(r["id"]),
        "course_id": str(r["course_id"]),
        "question": r["question"],
        "topic_id": str(r["topic_id"]) if r["topic_id"] else None,
        "topic_title": r["topic_title"],
        "answer": r["answer"],
        "score": r["score"],
        "created_at": r["created_at"],
        "answered_at": r["answered_at"],
    }
    if answered:  # örnek cevap ve temel noktalar cevaptan sonra açılır
        out |= {
            "feedback": r["feedback"],
            "covered": r["covered"] or [],
            "missing": r["missing"] or [],
            "reference": r["reference"],
            "key_points": r["key_points"],
            "source": {"document_id": str(r["document_id"]), "file_name": r["file_name"], "page": r["page"]} if r["document_id"] else None,
        }
    return out


def _own_open(conn: psycopg.Connection, qid: str, user_id: str) -> dict:
    _uuid(qid, "Soru bulunamadı.")
    row = conn.execute(f"select {OPEN_COLS} {OPEN_FROM} where o.id = %s and o.user_id = %s", (qid, user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Soru bulunamadı.")
    return row


@router.post("/courses/{course_id}/open-questions", status_code=201)
def create_open_question(course_id: str, body: NewOpenQuestion, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    topic_ids = None
    if body.topic_ids:
        topic_ids = [_uuid(t, "Geçersiz konu seçimi.") for t in body.topic_ids]
    excerpts = quiz_mod.pick_excerpts(conn, course_id, user.id, topic_ids, 3)
    if not excerpts:
        raise HTTPException(400, "Soru üretecek içerik yok. Önce bu derse dosya yükleyin.")
    charge_ai(conn, user.id)
    q = _llm(openq.generate, excerpts)
    row = conn.execute(
        "insert into open_questions (course_id, user_id, topic_id, chunk_id, question, reference, key_points) "
        "values (%s, %s, %s, %s, %s, %s, %s) returning id",
        (course_id, user.id, q.excerpt.topic_id, q.excerpt.chunk_id, q.question, q.reference, Jsonb(q.key_points)),
    ).fetchone()
    return _open_view(_own_open(conn, str(row["id"]), user.id))


@router.get("/courses/{course_id}/open-questions")
def list_open_questions(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    rows = conn.execute(
        f"select {OPEN_COLS} {OPEN_FROM} where o.course_id = %s and o.user_id = %s order by o.created_at desc limit 50",
        (course_id, user.id),
    ).fetchall()
    return [_open_view(r) for r in rows]


@router.get("/open-questions/{qid}")
def get_open_question(qid: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    return _open_view(_own_open(conn, qid, user.id))


@router.post("/open-questions/{qid}/answer")
def answer_open_question(qid: str, body: OpenAnswer, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    row = _own_open(conn, qid, user.id)
    if row["score"] is not None:
        raise HTTPException(409, "Bu soruyu zaten cevapladınız. Yeni bir soru isteyin.")
    answer = body.answer.strip()
    if len(answer) < 3:
        raise HTTPException(400, "Lütfen bir cevap yazın.")
    charge_ai(conn, user.id)
    g = _llm(openq.grade, row["question"], row["excerpt"] or "", row["reference"], row["key_points"], answer)
    conn.execute(
        "update open_questions set answer = %s, score = %s, feedback = %s, covered = %s, missing = %s, answered_at = now() where id = %s",
        (answer, g["score"], g["feedback"], Jsonb(g["covered"]), Jsonb(g["missing"]), row["id"]),
    )
    if g["score"] < 60 and row["topic_id"]:
        cards_mod.bring_forward(conn, user.id, [str(row["topic_id"])])
    return _open_view(_own_open(conn, qid, user.id))


# --- Çevrimdışı flashcard ve hatırlatmalar --------------------------------


@router.get("/courses/{course_id}/flashcards/offline")
def offline_cards(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    """Öğrenilmemiş tüm kartlar ve vade zamanları: uygulama bunları cihazda saklayıp internetsiz çalıştırır."""
    _own_course(conn, course_id, user.id)
    rows = conn.execute(
        "select f.id, f.front, f.back, f.known_streak, f.due_at, f.topic_id, t.title as topic_title, c.page, c.document_id, d.file_name "
        "from flashcards f left join topics t on t.id = f.topic_id left join chunks c on c.id = f.chunk_id "
        "left join documents d on d.id = c.document_id "
        "where f.course_id = %s and f.user_id = %s and f.known_streak < %s order by f.due_at limit 500",
        (course_id, user.id, cards_mod.LEARNED_STREAK),
    ).fetchall()
    return [
        {
            "id": str(r["id"]),
            "front": r["front"],
            "back": r["back"],
            "known_streak": r["known_streak"],
            "due_at": r["due_at"],
            "topic_id": str(r["topic_id"]) if r["topic_id"] else None,
            "topic_title": r["topic_title"],
            "source": {"document_id": str(r["document_id"]), "file_name": r["file_name"], "page": r["page"]} if r["document_id"] else None,
        }
        for r in rows
    ]


@router.get("/me/reminder")
def reminder(at: datetime, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    """Verilen zamanda tekrar bekleyecek kart sayısı (uygulama yerel bildirimin metnini buna göre kurar)."""
    rows = conn.execute(
        "select c.id, c.name, count(f.id) as due from courses c join flashcards f on f.course_id = c.id "
        "where c.user_id = %s and f.known_streak < %s and f.due_at <= %s group by c.id order by due desc",
        (user.id, cards_mod.LEARNED_STREAK, at),
    ).fetchall()
    return {"at": at, "total": sum(r["due"] for r in rows), "courses": [{"id": str(r["id"]), "name": r["name"], "due": r["due"]} for r in rows]}
