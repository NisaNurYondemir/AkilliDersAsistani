"""Plan günlerini öğrenci istemeden hazırlar: sıradaki DAYS gün her zaman hazır bekler.

Bütün planı baştan üretmek ortak Gemini kotasını bir anda bitirirdi. Bunun yerine bir gün bitince arkadan yenisi
hazırlanır. Ücretsiz sunucu boştayken uyuduğu için hazırlık günün kendisine bırakılmaz; plan kurulunca, gün
bitince, plan değişince ve sunucu her uyandığında yapılır.
"""

import logging
import threading
import time

import psycopg

from .config import get_settings
from .db import connect

log = logging.getLogger(__name__)

DAYS = 3
START_DELAY = 45          # açılıştan sonra: yeni sürüm yayınlanırken eski sunucu kapanmış olsun
SCAN_SECONDS = 60 * 60
RETRY_SECONDS = 10 * 60   # kota dolduysa; her başarısızlıkta iki katına çıkar
RETRY_MAX = 2 * 60 * 60
ACTIVE_DAYS = 7           # bu kadar gündür uğramayan öğrenci için kota harcanmaz

_wake = threading.Condition()
_queue: dict[str, dict] = {}  # ders -> {"at", "fails", "rewrite"}


def kick(course_id: str, delay: float = 0, rewrite: bool = False, soft: bool = False) -> None:
    """Dersin sıradaki günlerini hazırlanmak üzere sıraya koyar.

    soft: ders zaten sıradaysa (ör. kota için bekliyorsa) zamanını değiştirmez.
    rewrite: hazır ama okunmamış notlar planın not uzunluğuna göre yeniden yazılır.
    """
    with _wake:
        old = _queue.get(course_id)
        if old and soft:
            return
        _queue[course_id] = {"at": time.monotonic() + delay, "fails": 0, "rewrite": rewrite or bool(old and old["rewrite"])}
        _wake.notify()


def upcoming(days: list[dict]) -> list[dict]:
    return [d for d in days if not d["done"] and d["kind"] != "bos" and d["topic_ids"]][:DAYS]


def process(course_id: str, rewrite: bool = False, database_url: str | None = None) -> bool:
    """Dersin eksik günlerini hazırlar; hepsi hazırsa True döner."""
    from . import daily, jobs, routes2

    url = database_url or get_settings().database_url
    with connect(url) as conn:
        course = conn.execute("select id, user_id::text as user_id, name, exam_type from courses where id = %s", (course_id,)).fetchone()
        if course is None:
            return True
        user_id = course["user_id"]
        row, days = routes2._load_days(conn, course_id, user_id, routes2._local_today(routes2.DEFAULT_TZ))
        if row is None:
            return True
        daily.release_orphans(conn, course_id, [d["id"] for d in days])
        length = row["settings"].get("note_length", "orta")
        ahead = upcoming(days)
        missing = [d for d in ahead if daily.view(conn, course_id, d) is None]
        daily.release_days(conn, [d["id"] for d in missing])
        ok = True
        if ahead and ahead[0] not in missing:
            ok = _quietly(daily.warm_review, conn, course, user_id, ahead[0])
    # Öğrenci ilk günü hemen açabilir; o tek başına, kalanların notları birlikte (daha az istekle) hazırlanır.
    for i, day in enumerate(missing):
        if i == 1:
            with daily.course_lock(course_id), connect(url) as conn:
                _quietly(daily.warm, conn, course, user_id, missing[1:], length)
        if not jobs.run_auto(url, course_id, user_id, day["id"]):
            return False
    if rewrite:
        for day in ahead:
            with daily.course_lock(course_id), connect(url) as conn:
                ok = _quietly(daily.relength, conn, course, user_id, day, length) and ok
    return ok


def _quietly(f, *args) -> bool:
    try:
        f(*args)
        return True
    except psycopg.Error:
        raise
    except Exception as e:  # kota, hak ya da model hatası: sonra yeniden denenir
        log.warning("Önceden hazırlama ertelendi: %s", getattr(e, "detail", e))
        return False


def scan() -> None:
    """Son günlerde çalışan öğrencilerin planlarını sıraya koyar."""
    with connect() as conn:
        rows = conn.execute(
            "select p.course_id::text as id from study_plans p where p.created_at > now() - %(d)s * interval '1 day' "
            "or exists (select 1 from questions q where q.user_id = p.user_id and q.answered_at > now() - %(d)s * interval '1 day')",
            {"d": ACTIVE_DAYS},
        ).fetchall()
    for r in rows:
        kick(r["id"], soft=True)


def _next(timeout: float) -> tuple[str, dict] | None:
    """Zamanı gelen dersi verir; yoksa gelene ya da timeout dolana kadar bekler."""
    with _wake:
        now = time.monotonic()
        if not _queue or min(e["at"] for e in _queue.values()) > now:
            first = min((e["at"] - now for e in _queue.values()), default=timeout)
            _wake.wait(max(0.1, min(timeout, first)))
            now = time.monotonic()
        course_id = min(_queue, key=lambda c: _queue[c]["at"], default=None)
        if course_id is None or _queue[course_id]["at"] > now:
            return None
        return course_id, _queue.pop(course_id)


def start(stop: threading.Event) -> None:
    def loop() -> None:
        from . import jobs

        next_scan = time.monotonic() + START_DELAY
        while not stop.is_set():
            try:
                if time.monotonic() >= next_scan:
                    next_scan = time.monotonic() + SCAN_SECONDS
                    with connect() as conn:
                        jobs.revive(conn, get_settings().database_url)
                    scan()
                item = _next(min(30.0, max(0.1, next_scan - time.monotonic())))
            except Exception:
                log.exception("Günler önceden hazırlanamadı")
                stop.wait(60)
                continue
            if item is None or stop.is_set():
                continue
            course_id, entry = item
            try:
                ok = process(course_id, entry["rewrite"])
            except Exception:
                log.exception("Günler önceden hazırlanamadı: %s", course_id)
                ok = False
            if not ok:
                with _wake:
                    wait = min(RETRY_MAX, RETRY_SECONDS * 2 ** entry["fails"])
                    _queue.setdefault(course_id, {**entry, "at": time.monotonic() + wait, "fails": entry["fails"] + 1})

    threading.Thread(target=loop, daemon=True, name="hazirlik").start()
