"""Kişi başı günlük yapay zeka sınırı: ortak Gemini kotasını tek kişinin bitirmesini önler."""

import psycopg
from fastapi import HTTPException

from .config import get_settings


def charge_ai(conn: psycopg.Connection, user_id: str) -> None:
    limit = get_settings().daily_ai_limit
    if limit <= 0:
        return
    used = conn.execute(
        "insert into ai_usage (user_id, day, used) values (%s, current_date, 1) "
        "on conflict (user_id, day) do update set used = ai_usage.used + 1 returning used",
        (user_id,),
    ).fetchone()["used"]
    if used > limit:
        raise HTTPException(429, f"Bugünkü yapay zeka hakkın doldu ({limit} istek). Hazır testlerini ve kartlarını çalışmaya devam edebilirsin.")
