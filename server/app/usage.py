"""Kişi başı günlük yapay zeka sınırı: ortak Gemini kotasını tek kişinin bitirmesini önler."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from fastapi import HTTPException

from .config import get_settings


def charge_ai(conn: psycopg.Connection, user_id: str) -> None:
    limit = get_settings().daily_ai_limit
    if limit <= 0:
        return
    row = conn.execute(
        "insert into ai_usage (user_id, day, used) values (%s, current_date, 1) "
        "on conflict (user_id, day) do update set used = ai_usage.used + 1 where ai_usage.used < %s returning used",
        (user_id, limit),
    ).fetchone()
    if row is None:
        raise HTTPException(429, f"Bugünkü yapay zeka hakkın doldu ({limit} istek). Hazır testlerini, notlarını ve kartlarını çalışmaya devam edebilirsin.")


def refund_ai(conn: psycopg.Connection, user_id: str) -> None:
    conn.execute("update ai_usage set used = greatest(used - 1, 0) where user_id = %s and day = current_date", (user_id,))


def charge_chat(conn: psycopg.Connection, user_id: str) -> None:
    """Sohbet kotası bol modellerle çalışır; hazırlama haklarını tüketmesin diye ayrı sayılır."""
    limit = get_settings().daily_chat_limit
    if limit <= 0:
        return
    row = conn.execute(
        "insert into ai_usage (user_id, day, used, chat) values (%s, current_date, 0, 1) "
        "on conflict (user_id, day) do update set chat = ai_usage.chat + 1 where ai_usage.chat < %s returning chat",
        (user_id, limit),
    ).fetchone()
    if row is None:
        raise HTTPException(429, f"Bugünkü soru sorma hakkın doldu ({limit} soru). Yarın yenilenir.")


@contextmanager
def ai_credit(conn: psycopg.Connection, user_id: str) -> Iterator[None]:
    """Bir istek hakkı kullanır; istek başarısız olursa hakkı geri verir."""
    charge_ai(conn, user_id)
    try:
        yield
    except Exception:
        refund_ai(conn, user_id)
        raise


def usage(conn: psycopg.Connection, user_id: str) -> dict:
    row = conn.execute("select used from ai_usage where user_id = %s and day = current_date", (user_id,)).fetchone()
    return {"limit": get_settings().daily_ai_limit, "used": row["used"] if row else 0}
