"""Çalışma planı ve günlük akış, ilerleme paneli, özet ve kavram haritası, açık uçlu
sorular, çevrimdışı flashcard ve hatırlatmalar."""

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import ahead, daily
from . import flashcards as cards_mod
from . import open_questions as openq
from . import plan as plan_mod
from . import push
from . import quiz as quiz_mod
from . import summary as summary_mod
from .auth import User, get_current_user
from .db import get_conn
from .llm import LLMError
from .main import _own_course, _topic_progress
from .usage import ai_credit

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


Length = Literal["kisa", "orta", "uzun"]


class PlanSettings(BaseModel):
    study_days: int = Field(ge=1, le=plan_mod.MAX_DAYS)   # çalışma + test günleri
    review_days: int = Field(ge=0, le=plan_mod.MAX_DAYS)  # sondaki tekrar günleri
    topic_days: int = Field(ge=1, le=plan_mod.MAX_DAYS)   # konuların bitmesi istenen gün sayısı
    topic_ids: list[str] | None = None                    # boşsa dersin bütün konuları
    note_length: Length = "orta"                          # günlük çalışma notunun uzunluğu


class PlanDay(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    date: date
    kind: Literal["calisma", "test", "tekrar", "bos"]
    topic_ids: list[str] = Field(default=[], max_length=200)
    done: bool = False
    missed: bool = False


class PlanDays(BaseModel):
    days: list[PlanDay] = Field(min_length=1, max_length=plan_mod.MAX_DAYS)


def _load_days(conn: psycopg.Connection, course_id: str, user_id: str, today: date) -> tuple[dict | None, list[dict]]:
    """Planı okur; çalışılmadan geçen günler varsa konularını kalan günlere dağıtıp kaydeder."""
    with conn.transaction():
        row = conn.execute("select settings, days, notice from study_plans where course_id = %s for update", (course_id,)).fetchone()
        if row is None:
            return None, []
        # Dosyası silinen konular plandan düşer. Önceki sürümün günlerinde kimlik yoktur; burada verilir.
        alive = {t["id"] for t in _topic_progress(conn, course_id, user_id)}
        stored = [{**d, "id": d.get("id") or str(uuid.uuid4())} for d in row["days"]]
        days = [{**d, "topic_ids": [t for t in d["topic_ids"] if t in alive]} for d in stored]
        days, notice = plan_mod.catch_up(days, today)
        if notice:
            old = row["notice"]
            if old:  # henüz okunmamış bildirimle birleşir
                notice = {"days": old["days"] + notice["days"], "topics": max(old["topics"], notice["topics"])}
            row["notice"] = notice
        if notice or stored != row["days"]:
            conn.execute("update study_plans set days = %s, notice = %s where course_id = %s", (Jsonb(days), Jsonb(row["notice"]) if row["notice"] else None, course_id))
    return row, days


def current_day(days: list[dict]) -> dict | None:
    """Sıradaki iş: bitmemiş ilk gün. Öğrenci bugünü bitirdiyse sonraki güne önden geçebilir."""
    return next((d for d in days if not d["done"] and d["kind"] != "bos" and d["topic_ids"]), None)


@router.get("/courses/{course_id}/plan")
def get_plan(
    course_id: str,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    _own_course(conn, course_id, user.id)
    exam = conn.execute("select exam_date from courses where id = %s", (course_id,)).fetchone()["exam_date"]
    today = _local_today(tz)
    row, days = _load_days(conn, course_id, user.id, today)
    now = current_day(days)
    packed = {str(r["day_id"]) for r in conn.execute("select day_id from day_packs where course_id = %s", (course_id,)).fetchall()}
    ready = [d["id"] for d in days if not d["done"] and d["id"] in packed and daily.view(conn, course_id, d)]
    if any(d["id"] not in ready for d in ahead.upcoming(days)):
        ahead.kick(course_id, soft=True)
    return {
        "today": today.isoformat(),
        "exam_date": exam.isoformat() if exam else None,
        "settings": {"note_length": "orta", **row["settings"]} if row else None,
        "days": days,
        "current_day_id": now["id"] if now else None,
        "ready_day_ids": ready,
        "notice": row["notice"] if row else None,
    }


@router.post("/courses/{course_id}/plan/notice/dismiss")
def dismiss_notice(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    conn.execute("update study_plans set notice = null where course_id = %s", (course_id,))
    return {"notice": None}


class NoteLength(BaseModel):
    note_length: Length


@router.put("/courses/{course_id}/plan/note-length")
def set_note_length(course_id: str, body: NoteLength, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    conn.execute("update study_plans set settings = settings || %s where course_id = %s", (Jsonb(body.model_dump()), course_id))
    ahead.kick(course_id, delay=5, rewrite=True)
    return body


def _plan_day(conn: psycopg.Connection, course_id: str, user_id: str, day_id: str, tz: int) -> tuple[dict, dict, list[dict]]:
    row, days = _load_days(conn, course_id, user_id, _local_today(tz))
    day = next((d for d in days if d["id"] == day_id), None)
    if row is None or day is None:
        raise HTTPException(404, "Bu gün planda yok. Planı yenile.")
    return row, day, days


@router.get("/courses/{course_id}/plan/days/{day_id}")
def get_plan_day(
    course_id: str,
    day_id: str,
    tz: int = DEFAULT_TZ,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    """Günün çalışma ekranı: tekrar, not ve test (henüz hazırlanmadıysa pack boştur)."""
    course = _own_course(conn, course_id, user.id)
    row, day, days = _plan_day(conn, course_id, user.id, day_id, tz)
    now = current_day(days)
    # Sonraki günler önceden hazır olsa da sırası gelince açılır.
    locked = not day["done"] and now is not None and now["id"] != day_id
    if not day["done"] and not locked:
        daily.add_review(conn, course, user.id, day)
    pack = None if locked else daily.view(conn, course_id, day)
    return {
        "today": _local_today(tz).isoformat(),
        "day": day,
        "number": days.index(day) + 1,
        "total": len(days),
        "note_length": row["settings"].get("note_length", "orta"),
        "locked": locked,
        "next_day_id": now["id"] if now and now["id"] != day_id else None,
        "pack": pack,
    }


@router.post("/courses/{course_id}/plan/days/{day_id}/read")
def mark_read(course_id: str, day_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    conn.execute("update day_packs set read_at = coalesce(read_at, now()) where course_id = %s and day_id::text = %s", (course_id, day_id))
    return {"read": True}


def prepare_day(course_id: str, day_id: str, length: str | None, user: User, conn: psycopg.Connection, auto: bool = False) -> None:
    """auto: öğrenci istemeden, sırası gelmeden hazırlanıyor."""
    course = _own_course(conn, course_id, user.id)
    with daily.course_lock(course_id):
        _prepare_day(course, day_id, length, user, conn, auto)


def _prepare_day(course: dict, day_id: str, length: str | None, user: User, conn: psycopg.Connection, auto: bool) -> None:
    course_id = str(course["id"])
    row, day, days = _plan_day(conn, course_id, user.id, day_id, DEFAULT_TZ)
    wanted = length or row["settings"].get("note_length", "orta")
    if daily.view(conn, course_id, day):
        if length:
            daily.rewrite_note(conn, course, user.id, day, length)
        return
    now = current_day(days)
    if not auto and now and now["id"] != day_id:
        raise HTTPException(409, "Günler sırayla ilerler. Önce sıradaki günü bitir.")
    daily.prepare(conn, course, user.id, day, wanted)


def complete_day(conn: psycopg.Connection, course_id: str, day_id: str) -> None:
    """Günün testi bitince gün tamamlanmış sayılır."""
    with conn.transaction():
        row = conn.execute("select days from study_plans where course_id = %s for update", (course_id,)).fetchone()
        if row:
            days = [{**d, "done": True} if d.get("id") == day_id else d for d in row["days"]]
            conn.execute("update study_plans set days = %s where course_id = %s", (Jsonb(days), course_id))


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
        "on conflict (course_id) do update set settings = excluded.settings, days = excluded.days, notice = null, created_at = now()",
        (course_id, user.id, Jsonb(body.model_dump(exclude={"topic_ids"})), Jsonb(days)),
    )
    ahead.kick(course_id)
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
    ahead.kick(course_id, delay=15)  # art arda değişiklikler bitsin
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


SUMMARY_COLS = "s.id, s.course_id, s.document_ids, s.length, s.content, s.created_at"


class NewSummary(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=50)
    length: Length = "orta"


def _summary_view(conn: psycopg.Connection, row: dict, full: bool = True) -> dict:
    names = conn.execute(
        "select id::text as id, file_name from documents where id = any(%s::uuid[])", (row["document_ids"],)
    ).fetchall()
    by_id = {n["id"]: n["file_name"] for n in names}
    out = {
        "id": str(row["id"]),
        "course_id": str(row["course_id"]),
        "documents": [{"id": d, "file_name": by_id[d]} for d in row["document_ids"] if d in by_id],
        "length": row["length"],
        "created_at": row["created_at"],
    }
    if full:
        # Önceki sürümün tek dosyalık özetlerinde dosya kimliği yazmaz.
        only = row["document_ids"][0]
        content = row["content"]
        out["summary"] = {**content, **{k: [{"document_id": only, **x} for x in content.get(k, [])] for k in ("sections", "key_points", "concepts")}}
    return out


def _own_summary(conn: psycopg.Connection, summary_id: str, user_id: str) -> dict:
    row = conn.execute(f"select {SUMMARY_COLS} from course_summaries s where s.id = %s and s.user_id = %s", (_uuid(summary_id, "Özet bulunamadı."), user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Özet bulunamadı.")
    return row


@router.get("/courses/{course_id}/summaries")
def list_summaries(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    rows = conn.execute(f"select {SUMMARY_COLS} from course_summaries s where s.course_id = %s order by s.created_at desc", (course_id,)).fetchall()
    return [_summary_view(conn, r, full=False) for r in rows]


@router.get("/summaries/{summary_id}")
def get_summary(summary_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    return _summary_view(conn, _own_summary(conn, summary_id, user.id))


@router.delete("/summaries/{summary_id}")
def delete_summary(summary_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    conn.execute("delete from course_summaries where id = %s", (_own_summary(conn, summary_id, user.id)["id"],))
    return {"deleted": True}


def create_summary(course_id: str, body: NewSummary, user: User, conn: psycopg.Connection) -> dict:
    """Seçilen kaynakların tek özetini üretip saklar."""
    _own_course(conn, course_id, user.id)
    docs = [_own_document(conn, d, user.id) for d in dict.fromkeys(body.document_ids)]
    if any(str(d["course_id"]) != course_id for d in docs):
        raise HTTPException(404, "Dosya bulunamadı.")
    if any(d["status"] != "hazir" for d in docs):
        raise HTTPException(409, "Seçilen kaynaklardan biri henüz hazır değil.")
    with ai_credit(conn, user.id):
        content = _llm(summary_mod.summarize, conn, docs, body.length)
    row = conn.execute(
        "insert into course_summaries (course_id, user_id, document_ids, length, content) values (%s, %s, %s, %s, %s) returning id",
        (course_id, user.id, Jsonb([str(d["id"]) for d in docs]), body.length, Jsonb(content)),
    ).fetchone()
    return get_summary(str(row["id"]), user, conn)


class MapParams(BaseModel):
    topic_ids: list[str] | None = None


@router.get("/courses/{course_id}/concept-map")
def get_concept_map(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    row = conn.execute("select content, created_at from concept_maps where course_id = %s", (course_id,)).fetchone()
    if row is None:
        return {"map": None, "created_at": None}
    docs = conn.execute(
        "select distinct on (c.topic_id) c.topic_id::text as topic_id, d.file_name from chunks c join documents d on d.id = c.document_id "
        "where c.course_id = %s and c.topic_id is not null order by c.topic_id, c.page",
        (course_id,),
    ).fetchall()
    return {"map": summary_mod.upgrade_map(row["content"], {d["topic_id"]: d["file_name"] for d in docs}), "created_at": row["created_at"]}


def make_concept_map(course_id: str, body: MapParams, user: User, conn: psycopg.Connection) -> None:
    _own_course(conn, course_id, user.id)
    topic_ids = [_uuid(t, "Geçersiz konu seçimi.") for t in body.topic_ids] if body.topic_ids else None
    with ai_credit(conn, user.id):
        content = _llm(summary_mod.build_concept_map, conn, course_id, user.id, topic_ids)
    conn.execute(
        "insert into concept_maps (course_id, user_id, content) values (%s, %s, %s) "
        "on conflict (course_id) do update set content = excluded.content, created_at = now()",
        (course_id, user.id, Jsonb(content)),
    )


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


def create_open_question(course_id: str, body: NewOpenQuestion, user: User, conn: psycopg.Connection) -> dict:
    _own_course(conn, course_id, user.id)
    topic_ids = None
    if body.topic_ids:
        topic_ids = [_uuid(t, "Geçersiz konu seçimi.") for t in body.topic_ids]
    excerpts = quiz_mod.pick_excerpts(conn, course_id, user.id, topic_ids, 3)
    if not excerpts:
        raise HTTPException(400, "Soru üretecek içerik yok. Önce bu derse dosya yükleyin.")
    with ai_credit(conn, user.id):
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
    with ai_credit(conn, user.id):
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
def reminder(at: datetime, tz: int = DEFAULT_TZ, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    """Verilen zamanda gösterilecek bildirim (telefon uygulaması yerel bildirimini buna göre kurar)."""
    return {"at": at, "message": push.message(conn, user.id, (at + timedelta(minutes=tz)).date(), at)}
