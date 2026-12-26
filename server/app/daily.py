"""Planın günlük akışı: önceki yanlışların tekrarı → çalışma notu → günün testi.

Not ve sorular tek istekte üretilir. Konunun notu ve artan sorular saklandığı için aynı konu tekrar
geldiğinde çoğu zaman yeni istek gerekmez.
"""

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import bank, quiz as quiz_mod
from .flashcards import topic_excerpts
from .llm import LLMError, parse
from .usage import ai_credit

TOPICS_PER_CALL = 6
REVIEW_TOPICS = 5
LENGTHS = {
    "kisa": "Her konunun text alanı 2-3 cümle olsun; yalnız en önemli fikir.",
    "orta": "Her konunun text alanı 5-7 cümle olsun; fikir, neden önemli olduğu ve nasıl işlediği.",
    "uzun": "Her konunun text alanı 10-14 cümle olsun; adım adım anlatım, koşullar, istisnalar ve bir örnek.",
}

NOTE_SYSTEM = (
    quiz_mod.SYSTEM
    + "\n\nBu görevde iki iş yaparsın. Önce her konu için öğrencinin o gün okuyacağı çalışma notunu yazarsın:\n"
    "- text: kaynağın bu konuda anlattığı; cümleleri kopyalamadan, sade Türkçeyle, öğretmen gibi açıkla.\n"
    "- extra: kaynakta olmayan ama anlamayı kolaylaştıran kendi bilgin (örnek, benzetme, sık yapılan hata); 1-2 cümle, yoksa boş.\n"
    "- brief: konuyu yarın tek bakışta hatırlatacak en fazla 2 cümlelik öz.\n"
    "Sonra bu konulardan soruları yazarsın. Notu okuyan öğrenci soruları çözebilmeli, ama soru nottaki cümlenin tekrarı olmamalı."
)


class NoteSection(BaseModel):
    topic: int = Field(description="Konu numarası")
    text: str
    extra: str = ""
    brief: str


class DayContent(BaseModel):
    sections: list[NoteSection]
    questions: list[quiz_mod.GenQuestion]


def test_size(topics: int) -> int:
    return max(5, min(12, topics * 2))


def _generate(conn: psycopg.Connection, course: dict, user_id: str, topics: list[dict], length: str) -> None:
    """Konuların notunu ve sorularını tek istekte üretip saklar."""
    per_topic = max(2, min(5, 20 // len(topics)))
    excerpts: list[quiz_mod.Excerpt] = []
    parts = []
    first: dict[int, quiz_mod.Excerpt] = {}
    for i, t in enumerate(topics, start=1):
        found = topic_excerpts(conn, t["id"], per_topic)
        if not found:
            continue
        first[i] = found[0]
        lines = [f"### Konu {i}: {t['title']}"]
        for e in found:
            excerpts.append(e)
            lines.append(f"[{len(excerpts)}] (sayfa {e.page})\n{e.content}")
        parts.append("\n\n".join(lines))
    if not excerpts:
        raise HTTPException(400, "Bu günün konularında okunabilir içerik yok.")
    ask = max(test_size(len(topics)), len(topics) * 3)
    prompt = "\n\n".join(parts) + f"\n\n{LENGTHS[length]}\n\n" + quiz_mod.ask_text(ask, course["exam_type"], bank.MIX, bank.used_stems(conn, str(course["id"])))
    with ai_credit(conn, user_id):
        result = parse(prompt, DayContent, system=NOTE_SYSTEM, effort="high")
        sections = {s.topic: s for s in result.sections if s.topic in first and s.text.strip()}
        if not sections:
            raise LLMError("Çalışma notu üretilemedi. Lütfen tekrar deneyin.")
    bank.add(conn, str(course["id"]), user_id, quiz_mod.check(result.questions, excerpts, course["exam_type"], bank.MIX))
    for i, s in sections.items():
        e = first[i]
        doc = conn.execute("select document_id from chunks where id = %s", (e.chunk_id,)).fetchone()
        content = {"text": s.text.strip(), "extra": s.extra.strip(), "brief": s.brief.strip(), "document_id": str(doc["document_id"]), "page": e.page}
        conn.execute(
            "insert into topic_notes (topic_id, length, user_id, content) values (%s, %s, %s, %s) "
            "on conflict (topic_id, length) do update set content = excluded.content, created_at = now()",
            (topics[i - 1]["id"], length, user_id, Jsonb(content)),
        )


def _notes(conn: psycopg.Connection, topic_ids: list[str], length: str | None = None) -> dict[str, dict]:
    rows = conn.execute(
        "select distinct on (topic_id) topic_id, content from topic_notes where topic_id = any(%s::uuid[]) "
        + ("and length = %s " if length else "")
        + "order by topic_id, created_at desc",
        (topic_ids, length) if length else (topic_ids,),
    ).fetchall()
    return {str(r["topic_id"]): r["content"] for r in rows}


def _topics(conn: psycopg.Connection, course_id: str, ids: list[str]) -> list[dict]:
    rows = conn.execute("select id::text as id, title from topics where course_id = %s and id = any(%s::uuid[])", (course_id, ids)).fetchall()
    by_id = {r["id"]: r for r in rows}
    return [by_id[i] for i in ids if i in by_id]


# --- Önceki yanlışların tekrarı ---------------------------------------------

MISSED = (
    "from questions q join quizzes z on z.id = q.quiz_id join topics t on t.id = q.topic_id "
    "where z.course_id = %(course)s and z.user_id = %(user)s and z.finished_at is not null and z.day_id is distinct from %(day)s::uuid "
    "and q.topic_id is not null and q.reviewed_at is null and not q.flagged "
    "and (q.chosen_index <> q.correct_index or q.hint_used)"
)


def _build_review(conn: psycopg.Connection, course: dict, user_id: str, day_id: str) -> tuple[list[dict] | None, str | None]:
    course_id = str(course["id"])
    missed = conn.execute(
        f"select q.topic_id::text as topic_id, t.title, q.chunk_id, q.stem, q.options, q.correct_index, q.explanation, q.hint, q.difficulty {MISSED} "
        "order by z.finished_at desc, q.position",
        {"course": course_id, "user": user_id, "day": day_id},
    ).fetchall()
    if not missed:
        return None, None
    ids = list(dict.fromkeys(m["topic_id"] for m in missed))[:REVIEW_TOPICS]
    notes = _notes(conn, ids)
    review = []
    for t in ids:
        m = next(x for x in missed if x["topic_id"] == t)
        review.append({"topic_id": t, "title": m["title"], "brief": notes.get(t, {}).get("brief") or m["explanation"]})
    count = max(3, min(8, len(ids) * 2))
    try:
        bank.ensure(conn, course, user_id, ids, bank.MIX, count)
        questions = bank.draw(conn, course_id, ids, bank.MIX, count)
    except (LLMError, HTTPException):
        # Hak ya da kota yoksa yanlış yapılan soruların kendisi yeniden sorulur.
        questions = sorted((m for m in missed if m["topic_id"] in ids), key=lambda q: bank.ORDER.get(q["difficulty"], 1))[:count]
    return review, bank.create_quiz(conn, course_id, user_id, questions, purpose="tekrar", day_id=day_id)


def finish_review(conn: psycopg.Connection, quiz_id: str) -> None:
    """Tekrar testi bitince o konuların eski yanlışları tekrar edilmiş sayılır; bu testteki yanlışlar ertesi güne kalır."""
    conn.execute(
        "update questions q set reviewed_at = now() from quizzes z, quizzes r "
        "where r.id = %(quiz)s and z.id = q.quiz_id and z.course_id = r.course_id and z.id <> r.id and z.finished_at < r.finished_at "
        "and q.reviewed_at is null and q.topic_id in (select topic_id from questions where quiz_id = %(quiz)s)",
        {"quiz": quiz_id},
    )


# --- Günün hazırlanması -------------------------------------------------------


def _day_note(conn: psycopg.Connection, course: dict, user_id: str, day: dict, topics: list[dict], length: str) -> list[dict] | None:
    if day["kind"] == "test":
        return None
    # Tekrar gününde kısa özetler yeter; konunun eldeki herhangi bir notu kullanılır.
    review_day = day["kind"] == "tekrar"
    ids = [t["id"] for t in topics]
    ready = _notes(conn, ids, None if review_day else length)
    todo = [t for t in topics if t["id"] not in ready]
    for i in range(0, len(todo), TOPICS_PER_CALL):
        _generate(conn, course, user_id, todo[i : i + TOPICS_PER_CALL], "kisa" if review_day else length)
    ready = _notes(conn, ids, None if review_day else length)
    out = []
    for t in topics:
        if n := ready.get(t["id"]):
            short = {"text": n["brief"], "extra": ""} if review_day and n["brief"] else {}
            out.append({**n, **short, "topic_id": t["id"], "title": t["title"]})
    return out


def rewrite_note(conn: psycopg.Connection, course: dict, user_id: str, day: dict, length: str) -> None:
    """Hazırlanmış günün notunu başka uzunlukta yazar; testi değişmez."""
    topics = _topics(conn, str(course["id"]), day["topic_ids"])
    note = _day_note(conn, course, user_id, day, topics, length)
    conn.execute("update day_packs set note = %s, length = %s where day_id = %s", (Jsonb(note) if note else None, length, day["id"]))


def prepare(conn: psycopg.Connection, course: dict, user_id: str, day: dict, length: str) -> None:
    """Günün tekrarını, notunu ve testini hazırlar. Yarım kalırsa saklanan parçalar yeniden üretilmez."""
    course_id = str(course["id"])
    topics = _topics(conn, course_id, day["topic_ids"])
    if day["kind"] == "bos" or not topics:
        raise HTTPException(400, "Bu günde çalışılacak konu yok. Önce güne konu ekle.")
    ids = [t["id"] for t in topics]
    count = test_size(len(ids))
    note = _day_note(conn, course, user_id, day, topics, length)
    bank.ensure(conn, course, user_id, ids, bank.MIX, count)
    # Tekrar soruları, günün soruları bankadan ayrıldıktan sonra kurulur; ikisi aynı soruları paylaşmaz.
    with conn.transaction():
        questions = bank.draw(conn, course_id, ids, bank.MIX, count)
        quiz_id = bank.create_quiz(conn, course_id, user_id, questions, purpose="gun", day_id=day["id"])
    review, review_quiz = _build_review(conn, course, user_id, day["id"])
    conn.execute(
        "insert into day_packs (day_id, course_id, user_id, topic_ids, length, note, quiz_id, review, review_quiz_id) values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "on conflict (day_id) do update set topic_ids = excluded.topic_ids, length = excluded.length, note = excluded.note, quiz_id = excluded.quiz_id, "
        "review = excluded.review, review_quiz_id = excluded.review_quiz_id, read_at = null, created_at = now()",
        (day["id"], course_id, user_id, Jsonb(ids), length, Jsonb(note) if note else None, quiz_id, Jsonb(review) if review else None, review_quiz),
    )


def view(conn: psycopg.Connection, course_id: str, day: dict) -> dict | None:
    """Hazırlanmış gün; konuları sonradan değiştiyse ve testi bitmediyse yeniden hazırlanması için None döner."""
    p = conn.execute(
        "select p.*, z.finished_at as quiz_done, r.finished_at as review_done from day_packs p "
        "left join quizzes z on z.id = p.quiz_id left join quizzes r on r.id = p.review_quiz_id where p.day_id = %s and p.course_id = %s",
        (day["id"], course_id),
    ).fetchone()
    if p is None or p["quiz_id"] is None:
        return None
    if set(p["topic_ids"]) != set(day["topic_ids"]) and p["quiz_done"] is None:
        return None
    return {
        "note": p["note"],
        "length": p["length"],
        "read": p["read_at"] is not None,
        "quiz_id": str(p["quiz_id"]),
        "quiz_done": p["quiz_done"] is not None,
        "review": p["review"],
        "review_quiz_id": str(p["review_quiz_id"]) if p["review_quiz_id"] else None,
        "review_done": p["review_done"] is not None,
    }
