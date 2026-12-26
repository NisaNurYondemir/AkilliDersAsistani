"""Planın günlük akışı: önceki yanlışların tekrarı → çalışma notu → günün testi.

Not ve test öğrenci gelmeden hazırlanır (bkz. ahead.py). Tekrar ise önceki günün yanlışlarına bağlıdır; gün
açılırken eldeki sorulardan kurulur ve modeli beklemez.

Not ve sorular tek istekte üretilir. Konunun notu ve artan sorular saklandığı için aynı konu tekrar
geldiğinde çoğu zaman yeni istek gerekmez.
"""

import threading
from collections import defaultdict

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


_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def course_lock(course_id: str) -> threading.Lock:
    """Aynı dersin günleri tek tek hazırlanır: öğrencinin isteği ile önceden hazırlama aynı içeriği iki kez üretmez."""
    return _locks[course_id]


def test_size(topics: int) -> int:
    return max(5, min(12, topics * 2))


def _to_ask(topics: int) -> int:
    """Günün testinden biraz fazla soru: elenen sorular ikinci isteğe yol açmasın, artanlar bankada kalsın."""
    return max(test_size(topics) + 1, topics * 3)


def _generate(conn: psycopg.Connection, course: dict, user_id: str, topics: list[dict], length: str, ask: int) -> None:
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


def _missed(conn: psycopg.Connection, course_id: str, user_id: str, day_id: str) -> list[dict]:
    return conn.execute(
        f"select q.topic_id::text as topic_id, t.title, q.chunk_id, q.stem, q.options, q.correct_index, q.explanation, q.hint, q.difficulty {MISSED} "
        "order by z.finished_at desc, q.position",
        {"course": course_id, "user": user_id, "day": day_id},
    ).fetchall()


def _review_topics(missed: list[dict]) -> tuple[list[str], int]:
    """Tekrar edilecek konular ve sorulacak soru sayısı."""
    ids = list(dict.fromkeys(m["topic_id"] for m in missed))[:REVIEW_TOPICS]
    return ids, max(3, min(8, len(ids) * 2))


def _untouched(conn: psycopg.Connection, quiz_id) -> bool:
    return conn.execute("select 1 from questions where quiz_id = %s and answered_at is not null limit 1", (quiz_id,)).fetchone() is None


def add_review(conn: psycopg.Connection, course: dict, user_id: str, day: dict) -> None:
    """Hazır günün başına önceki yanlışların tekrarını ekler; güne başlandıysa dokunmaz.

    Önce bankadaki yeni sorular kullanılır, yetmezse yanlış yapılan soruların kendisi yeniden sorulur.
    """
    course_id = str(course["id"])
    with conn.transaction():
        p = conn.execute("select review, read_at, quiz_id from day_packs where day_id = %s for update", (day["id"],)).fetchone()
        if p is None or p["review"] is not None or p["read_at"] is not None or not _untouched(conn, p["quiz_id"]):
            return
        missed = _missed(conn, course_id, user_id, day["id"])
        if not missed:
            return
        ids, count = _review_topics(missed)
        notes = _notes(conn, ids)
        review = []
        for t in ids:
            m = next(x for x in missed if x["topic_id"] == t)
            review.append({"topic_id": t, "title": m["title"], "brief": notes.get(t, {}).get("brief") or m["explanation"]})
        questions = bank.draw(conn, course_id, ids, bank.MIX, count)
        questions += [m for m in missed if m["topic_id"] in ids][: count - len(questions)]
        questions.sort(key=lambda q: bank.ORDER.get(q["difficulty"], 1))
        quiz_id = bank.create_quiz(conn, course_id, user_id, questions, purpose="tekrar", day_id=day["id"])
        conn.execute("update day_packs set review = %s, review_quiz_id = %s where day_id = %s", (Jsonb(review), quiz_id, day["id"]))


def warm_review(conn: psycopg.Connection, course: dict, user_id: str, day: dict) -> None:
    """Yanlış yapılan konular için bankaya önceden yeni soru koyar."""
    if conn.execute("select 1 from day_packs where day_id = %s and review is null and read_at is null", (day["id"],)).fetchone() is None:
        return
    if missed := _missed(conn, str(course["id"]), user_id, day["id"]):
        ids, count = _review_topics(missed)
        bank.ensure(conn, course, user_id, ids, bank.MIX, count)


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
        part = todo[i : i + TOPICS_PER_CALL]
        _generate(conn, course, user_id, part, "kisa" if review_day else length, _to_ask(len(part)))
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


def relength(conn: psycopg.Connection, course: dict, user_id: str, day: dict, length: str) -> None:
    """Planın not uzunluğu değişince hazır bekleyen, henüz okunmamış notu yeniler."""
    if day["kind"] == "calisma" and conn.execute(
        "select 1 from day_packs where day_id = %s and read_at is null and length <> %s", (day["id"], length)
    ).fetchone():
        rewrite_note(conn, course, user_id, day, length)


def warm(conn: psycopg.Connection, course: dict, user_id: str, days: list[dict], length: str) -> None:
    """Birkaç günün notlarını ve sorularını ortak isteklerle üretip saklar; günler sonra bunlardan kurulur."""
    need: dict[str, int] = {}
    for d in days:
        if d["kind"] == "calisma":
            share = -(-_to_ask(len(d["topic_ids"])) // len(d["topic_ids"]))
            for t in d["topic_ids"]:
                need[t] = need.get(t, 0) + share
    ready = _notes(conn, list(need), length)
    todo = [t for t in _topics(conn, str(course["id"]), list(need)) if t["id"] not in ready]
    for i in range(0, len(todo), TOPICS_PER_CALL):
        part = todo[i : i + TOPICS_PER_CALL]
        _generate(conn, course, user_id, part, length, min(bank.MAX_BATCH, sum(need[t["id"]] for t in part)))


def _release(conn: psycopg.Connection, quiz_id) -> None:
    """Başlanmamış testin sorularını bankaya geri koyar; plan değişince üretilmiş sorular boşa gitmez."""
    if quiz_id is None or not _untouched(conn, quiz_id):
        return
    with conn.transaction():
        conn.execute(
            "insert into question_bank (course_id, user_id, topic_id, chunk_id, stem, options, correct_index, explanation, hint, difficulty) "
            "select z.course_id, z.user_id, q.topic_id, q.chunk_id, q.stem, q.options, q.correct_index, q.explanation, q.hint, q.difficulty "
            "from questions q join quizzes z on z.id = q.quiz_id where z.id = %s and not q.flagged and not q.hint_used",
            (quiz_id,),
        )
        conn.execute("delete from quizzes where id = %s", (quiz_id,))


def release_orphans(conn: psycopg.Connection, course_id: str, day_ids: list[str]) -> None:
    """Plandan çıkan günlerin hazır içeriğini kaldırır."""
    with conn.transaction():
        for p in conn.execute(
            "delete from day_packs where course_id = %s and not (day_id = any(%s::uuid[])) returning quiz_id", (course_id, day_ids)
        ).fetchall():
            _release(conn, p["quiz_id"])


def release_days(conn: psycopg.Connection, day_ids: list[str]) -> None:
    """Konuları değişen günlerin soruları, günler yeniden kurulmadan önce hep birlikte bankaya döner."""
    for p in conn.execute("select quiz_id from day_packs where day_id = any(%s::uuid[])", (day_ids,)).fetchall():
        _release(conn, p["quiz_id"])


def prepare(conn: psycopg.Connection, course: dict, user_id: str, day: dict, length: str) -> None:
    """Günün notunu ve testini hazırlar. Yarım kalırsa saklanan parçalar yeniden üretilmez."""
    course_id = str(course["id"])
    topics = _topics(conn, course_id, day["topic_ids"])
    if day["kind"] == "bos" or not topics:
        raise HTTPException(400, "Bu günde çalışılacak konu yok. Önce güne konu ekle.")
    ids = [t["id"] for t in topics]
    count = test_size(len(ids))
    note = _day_note(conn, course, user_id, day, topics, length)
    if old := conn.execute("select quiz_id from day_packs where day_id = %s", (day["id"],)).fetchone():
        _release(conn, old["quiz_id"])
    if bank.available(conn, course_id, ids) < max(3, count - 2):  # bir iki soru eksik diye yeni istek harcanmaz
        bank.ensure(conn, course, user_id, ids, bank.MIX, count)
    with conn.transaction():
        questions = bank.draw(conn, course_id, ids, bank.MIX, count)
        quiz_id = bank.create_quiz(conn, course_id, user_id, questions, purpose="gun", day_id=day["id"])
        conn.execute(
            "insert into day_packs (day_id, course_id, user_id, topic_ids, length, note, quiz_id) values (%s, %s, %s, %s, %s, %s, %s) "
            "on conflict (day_id) do update set topic_ids = excluded.topic_ids, length = excluded.length, note = excluded.note, "
            "quiz_id = excluded.quiz_id, read_at = null, created_at = now()",
            (day["id"], course_id, user_id, Jsonb(ids), length, Jsonb(note) if note else None, quiz_id),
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
