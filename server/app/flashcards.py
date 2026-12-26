"""Konu başına flashcard üretimi, tekrar takvimi ve yanlış konuların kartlarını öne alma."""

import logging
import threading
import time
from datetime import datetime
from dataclasses import dataclass
from typing import Callable

import psycopg
from pydantic import BaseModel, Field

from .db import connect
from .llm import LLMError, parse
from .quiz import Excerpt

log = logging.getLogger(__name__)

LEARNED_STREAK = 3          # Üst üste 3 kez "Biliyorum" denen kart öğrenilmiş sayılır.
INTERVAL_DAYS = {1: 1, 2: 3, 3: 7}  # Biliyorum serisine göre bir sonraki tekrar.
AGAIN_MINUTES = 10          # "Tekrar göster" denen kart kısa süre sonra yine gelir.
TOPICS_PER_CALL = 6         # Az istek harcamak için konuları gruplar.
EXCERPTS_PER_TOPIC = 4
BATCH_PAUSE = 4.0           # Saniye; çağrılar arasında bekleme.

SYSTEM = (
    "Sen öğrenciler için çalışma kartı (flashcard) hazırlayan bir eğitim asistanısın. "
    "Verilen numaralı ders alıntılarından Türkçe kartlar yazarsın. Kurallar: ön yüz kısa bir soru "
    "ya da kavram adıdır; arka yüz 1-3 cümlelik, YALNIZCA alıntıdaki bilgiye dayanan cevaptır; "
    "her kart tek bir bilgiyi sorar; tanımlar, formüller, karşılaştırmalar ve sık yapılan hatalar "
    "önceliklidir; aynı bilgiyi iki kez sorma; alıntıda olmayan bilgi ekleme; "
    "alıntıdaki cümleyi boşluklu hale getirme, kavramın anlamını, nedenini ya da farkını sor."
)


class GenCard(BaseModel):
    excerpt: int = Field(description="Kartın dayandığı alıntı numarası")
    front: str = Field(description="Ön yüz: kısa soru veya kavram")
    back: str = Field(description="Arka yüz: 1-3 cümlelik cevap")


class GenCards(BaseModel):
    cards: list[GenCard]


@dataclass
class TopicGroup:
    topic_id: str
    title: str
    excerpts: list[Excerpt]


@dataclass
class NewCard:
    topic_id: str
    chunk_id: str
    front: str
    back: str


def build_prompt(groups: list[TopicGroup]) -> tuple[str, list[tuple[TopicGroup, Excerpt]]]:
    numbered: list[tuple[TopicGroup, Excerpt]] = []
    sections = []
    for g in groups:
        lines = [f"### Konu: {g.title}"]
        for e in g.excerpts:
            numbered.append((g, e))
            lines.append(f"[{len(numbered)}] (sayfa {e.page})\n{e.content}")
        sections.append("\n\n".join(lines))
    prompt = (
        "\n\n".join(sections)
        + "\n\nHer konu için o konunun alıntılarından 4 ile 7 arası kart yaz. "
        "Her kartın excerpt alanına dayandığı alıntının numarasını yaz."
    )
    return prompt, numbered


def _norm(text: str) -> str:
    return " ".join(text.replace("İ", "i").replace("I", "ı").lower().split())


def validate(gen: GenCards, numbered: list[tuple[TopicGroup, Excerpt]], per_topic: int = 10) -> list[NewCard]:
    out: list[NewCard] = []
    seen: set[str] = set()
    counts: dict[str, int] = {}
    for c in gen.cards:
        front, back = c.front.strip(), c.back.strip()
        if not 1 <= c.excerpt <= len(numbered) or not front or not back or _norm(front) in seen:
            continue
        group, excerpt = numbered[c.excerpt - 1]
        if counts.get(group.topic_id, 0) >= per_topic:
            continue
        seen.add(_norm(front))
        counts[group.topic_id] = counts.get(group.topic_id, 0) + 1
        out.append(NewCard(group.topic_id, excerpt.chunk_id, front, back))
    return out


def generate_cards(groups: list[TopicGroup]) -> list[NewCard]:
    prompt, numbered = build_prompt(groups)
    return validate(parse(prompt, GenCards, system=SYSTEM, effort="medium"), numbered)


# --- Veritabanı -----------------------------------------------------------


def topics_without_cards(conn: psycopg.Connection, course_id: str, user_id: str) -> list[tuple[str, str]]:
    rows = conn.execute(
        "select t.id, t.title from topics t where t.course_id = %s and t.user_id = %s "
        "and not exists (select 1 from flashcards f where f.topic_id = t.id) "
        "and exists (select 1 from chunks c where c.topic_id = t.id) order by t.position",
        (course_id, user_id),
    ).fetchall()
    return [(str(r["id"]), r["title"]) for r in rows]


def topic_excerpts(conn: psycopg.Connection, topic_id: str, n: int = EXCERPTS_PER_TOPIC) -> list[Excerpt]:
    # Konunun sayfalarına yayılmış parçalar: sayfa sırasıyla eşit aralıklı seçim.
    rows = conn.execute(
        "select id, topic_id, page, content from chunks where topic_id = %s and length(content) > 40 order by page, id",
        (topic_id,),
    ).fetchall()
    if len(rows) > n:
        step = len(rows) / n
        rows = [rows[int(i * step)] for i in range(n)]
    return [Excerpt(str(r["id"]), str(r["topic_id"]), r["page"], r["content"]) for r in rows]


def insert_cards(conn: psycopg.Connection, course_id: str, user_id: str, cards: list[NewCard]) -> None:
    with conn.transaction():
        for c in cards:
            conn.execute(
                "insert into flashcards (course_id, user_id, topic_id, chunk_id, front, back) values (%s, %s, %s, %s, %s, %s)",
                (course_id, user_id, c.topic_id, c.chunk_id, c.front, c.back),
            )


# --- Arka plan üretimi ----------------------------------------------------

_lock = threading.Lock()
_jobs: dict[str, dict] = {}  # course_id -> {"running": bool, "error": str | None}


def job_status(course_id: str) -> dict:
    with _lock:
        return dict(_jobs.get(course_id, {"running": False, "error": None}))


def start_job(course_id: str) -> bool:
    """Aynı ders için ikinci bir üretim başlamasın; başladıysa True döner."""
    with _lock:
        if _jobs.get(course_id, {}).get("running"):
            return False
        _jobs[course_id] = {"running": True, "error": None}
        return True


def cancel_job(course_id: str) -> None:
    with _lock:
        _jobs.pop(course_id, None)


def run_generation(
    database_url: str,
    course_id: str,
    user_id: str,
    gen_fn: Callable[[list[TopicGroup]], list[NewCard]] | None = None,
    claimed: bool = False,
) -> None:
    """Kartı olmayan konular için kart üretir. Öğrenci isteyince çalışır."""
    if not claimed and not start_job(course_id):
        return
    gen_fn = gen_fn or generate_cards
    error = None
    try:
        with connect(database_url) as conn:
            todo = topics_without_cards(conn, course_id, user_id)
            for i in range(0, len(todo), TOPICS_PER_CALL):
                if i:
                    time.sleep(BATCH_PAUSE)
                groups = [TopicGroup(tid, title, topic_excerpts(conn, tid)) for tid, title in todo[i : i + TOPICS_PER_CALL]]
                groups = [g for g in groups if g.excerpts]
                if groups:
                    insert_cards(conn, course_id, user_id, gen_fn(groups))
    except LLMError as e:
        error = str(e)
    except Exception:
        log.exception("Kartlar üretilemedi: %s", course_id)
        error = "Kartlar üretilirken bir hata oluştu. Tekrar deneyin."
    finally:
        with _lock:
            _jobs[course_id] = {"running": False, "error": error}


# --- Tekrar ---------------------------------------------------------------


def review(conn: psycopg.Connection, card_id: str, user_id: str, known: bool, at: datetime | None = None) -> dict | None:
    """at: çevrimdışı yapılan tekrarlarda cihazdaki zaman (sonradan eşitlenir); yoksa şimdi."""
    if known:
        sql = (
            "update flashcards set known_streak = known_streak + 1, "
            "due_at = coalesce(%(at)s, now()) + (case least(known_streak + 1, 3) when 1 then %(d1)s when 2 then %(d2)s else %(d3)s end) * interval '1 day' "
            "where id = %(id)s and user_id = %(user)s returning id, known_streak, due_at"
        )
    else:
        sql = (
            "update flashcards set known_streak = 0, due_at = coalesce(%(at)s, now()) + %(again)s * interval '1 minute' "
            "where id = %(id)s and user_id = %(user)s returning id, known_streak, due_at"
        )
    params = {"at": at, "id": card_id, "user": user_id, "again": AGAIN_MINUTES, "d1": INTERVAL_DAYS[1], "d2": INTERVAL_DAYS[2], "d3": INTERVAL_DAYS[3]}
    row = conn.execute(sql, params).fetchone()
    if row:
        row["learned"] = row["known_streak"] >= LEARNED_STREAK
        conn.execute(
            "insert into reviews (user_id, course_id, card_id, known, created_at) "
            "select user_id, course_id, id, %s, coalesce(%s, now()) from flashcards where id = %s",
            (known, at, card_id),
        )
    return row


def bring_forward(conn: psycopg.Connection, user_id: str, topic_ids: list[str]) -> None:
    """Yanlış yapılan sorunun konusundaki kartlar ertesi günün tekrarına eklenir (öğrenilmiş olsalar bile)."""
    ids = [t for t in topic_ids if t]
    if not ids:
        return
    conn.execute(
        "update flashcards set due_at = least(due_at, date_trunc('day', now()) + interval '1 day'), "
        "known_streak = case when known_streak >= %s then 0 else known_streak end "
        "where user_id = %s and topic_id = any(%s::uuid[])",
        (LEARNED_STREAK, user_id, ids),
    )
