"""Günlük çalışma bildirimi: uygulama kapalıyken de tarayıcıya gelen web push.

Bildirim saatleri bellekte tutulur, veritabanına yalnız saat gelince bakılır; böylece ücretsiz veritabanı
boş yere uyanık kalmaz. Sunucu o saatte uykudaysa bildirim, sunucu uyanınca (en geç LATE_HOURS saat içinde) gider.
"""

import base64
import json
import logging
import os
import threading
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .auth import User, get_current_user
from .db import connect, get_conn

log = logging.getLogger(__name__)
router = APIRouter()

LATE_HOURS = 3
CHECK_SECONDS = 60
# Sunucu yalnız tarayıcıların bilinen bildirim servislerine istek atar.
PUSH_HOSTS = ("fcm.googleapis.com", "push.services.mozilla.com", "push.apple.com", "notify.windows.com")


def _key(conn: psycopg.Connection):
    """Bildirimleri imzalayan anahtar; ilk kullanımda üretilip veritabanında saklanır."""
    from py_vapid import Vapid01

    row = conn.execute("select value from app_keys where name = 'vapid'").fetchone()
    if row is None:
        fresh = Vapid01()
        fresh.generate_keys()
        conn.execute("insert into app_keys (name, value) values ('vapid', %s) on conflict do nothing", (fresh.private_pem().decode(),))
        row = conn.execute("select value from app_keys where name = 'vapid'").fetchone()
    return Vapid01.from_pem(row["value"].encode())


class Subscription(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: dict[str, str]
    hour: int = Field(ge=0, le=23)
    tz: int = Field(default=180, ge=-720, le=840)


class Endpoint(BaseModel):
    endpoint: str


@router.get("/push/key")
def public_key(user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    raw = _key(conn).public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return {"key": base64.urlsafe_b64encode(raw).decode().rstrip("=")}


@router.post("/push/subscribe")
def subscribe(body: Subscription, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    url = urlparse(body.endpoint)
    host = url.hostname or ""
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in PUSH_HOSTS) or not {"p256dh", "auth"} <= set(body.keys):
        raise HTTPException(400, "Bu tarayıcının bildirim servisi desteklenmiyor.")
    now = datetime.now(timezone.utc) + timedelta(minutes=body.tz)
    # Seçilen saat bugün geçtiyse ilk bildirim yarın gelir.
    sent = now.date() if now.hour >= body.hour else None
    conn.execute(
        "insert into push_subscriptions (endpoint, user_id, keys, hour, tz, sent_on) values (%s, %s, %s, %s, %s, %s) "
        "on conflict (endpoint) do update set user_id = excluded.user_id, keys = excluded.keys, hour = excluded.hour, tz = excluded.tz, sent_on = excluded.sent_on",
        (body.endpoint, user.id, Jsonb({k: body.keys[k] for k in ("p256dh", "auth")}), body.hour, body.tz, sent),
    )
    reload(conn)
    return {"hour": body.hour}


@router.post("/push/unsubscribe")
def unsubscribe(body: Endpoint, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    conn.execute("delete from push_subscriptions where endpoint = %s and user_id = %s", (body.endpoint, user.id))
    reload(conn)
    return {"hour": None}


# --- Gönderim ---------------------------------------------------------------

_lock = threading.Lock()
_schedule: list[dict] = []


def reload(conn: psycopg.Connection) -> None:
    rows = conn.execute("select endpoint, hour, tz, sent_on from push_subscriptions").fetchall()
    with _lock:
        _schedule[:] = rows


def due(row: dict, now: datetime) -> date | None:
    """Bildirimin zamanı geldiyse öğrencinin o günkü tarihi."""
    local = now + timedelta(minutes=row["tz"])
    if row["hour"] <= local.hour <= row["hour"] + LATE_HOURS and row["sent_on"] != local.date():
        return local.date()
    return None


def message(conn: psycopg.Connection, user_id: str, today: date, at: datetime | None = None) -> dict | None:
    """Bugün yapılacak iş yoksa None: boş bildirim gönderilmez."""
    plans = conn.execute(
        "select p.course_id::text as id, c.name, p.days from study_plans p join courses c on c.id = p.course_id where p.user_id = %s", (user_id,)
    ).fetchall()
    for p in plans:
        day = next((d for d in p["days"] if not d["done"] and d["kind"] != "bos" and d["topic_ids"]), None)
        if day and day["date"] <= today.isoformat():
            return {"title": "Bugünkü çalışman hazır", "body": f"{p['name']}: {len(day['topic_ids'])} konu seni bekliyor.", "url": f"/ders/{p['id']}/bugun"}
    cards = conn.execute(
        "select c.id::text as id, c.name, count(*) as n from flashcards f join courses c on c.id = f.course_id "
        "where f.user_id = %s and f.known_streak < 3 and f.due_at <= coalesce(%s, now()) group by c.id order by n desc limit 1",
        (user_id, at),
    ).fetchone()
    if cards:
        return {"title": "Tekrar zamanı", "body": f"{cards['name']}: {cards['n']} flashcard seni bekliyor.", "url": f"/ders/{cards['id']}/kartlar"}
    return None


def send(endpoint: str, keys: dict, payload: dict, vapid) -> int:
    """Gönderir; HTTP durum kodunu döner."""
    from pywebpush import WebPushException, webpush

    try:
        r = webpush(
            {"endpoint": endpoint, "keys": keys},
            data=json.dumps(payload),
            vapid_private_key=vapid,
            vapid_claims={"sub": os.environ.get("RENDER_EXTERNAL_URL", "https://example.com")},
            ttl=LATE_HOURS * 3600,
            timeout=15,
        )
        return r.status_code
    except WebPushException as e:
        return e.response.status_code if e.response is not None else 0


def tick(now: datetime | None = None, database_url: str | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    with _lock:
        ready = [(r["endpoint"], day) for r in _schedule if (day := due(r, now))]
    if not ready:
        return 0
    count = 0
    with connect(database_url) as conn:
        vapid = _key(conn)
        for endpoint, day in ready:
            row = conn.execute(
                "update push_subscriptions set sent_on = %s where endpoint = %s and sent_on is distinct from %s returning user_id::text as user_id, keys",
                (day, endpoint, day),
            ).fetchone()
            if row is None or (payload := message(conn, row["user_id"], day)) is None:
                continue
            status = send(endpoint, row["keys"], payload, vapid)
            if status in (404, 410):  # tarayıcı aboneliği kaldırmış
                conn.execute("delete from push_subscriptions where endpoint = %s", (endpoint,))
            elif status >= 400 or status == 0:
                log.warning("Bildirim gönderilemedi (%s)", status)
            else:
                count += 1
        reload(conn)
    return count


def start(stop: threading.Event) -> None:
    def loop() -> None:
        while True:
            try:
                tick()
            except Exception:
                log.exception("Bildirimler gönderilemedi")
            if stop.wait(CHECK_SECONDS):
                return

    threading.Thread(target=loop, daemon=True, name="bildirim").start()
