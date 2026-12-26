"""Çalışma planı ve çalışma serisi hesapları (dil modeli kullanmaz).

Plan, öğrencinin verdiği üç sayıdan kurulur: kaç gün çalışma ve test, kaç gün tekrar, konular kaç günde bitsin.
Kurulan plan saklanır ve öğrenci günleri elle değiştirebilir.
"""

import uuid
from datetime import date, timedelta

KINDS = ("calisma", "test", "tekrar", "bos")
LEVEL_ORDER = {"zayif": 0, None: 1, "orta": 2, "iyi": 3}
MAX_DAYS = 180


def make_plan(start: date, study_days: int, review_days: int, topic_days: int, topics: list[dict]) -> list[dict]:
    """topics: ders sırasıyla {"id", "level"}.

    - İlk topic_days gün: konular sırayla ve eşit dağıtılır. Konu sayısı günden azsa bir konu birkaç güne yayılır.
    - Kalan çalışma günleri: önce zayıf konulardan test.
    - Tekrar günleri: bütün konular, zayıflar başta olacak şekilde günlere bölünür.
    """
    if study_days < 1 or review_days < 0 or study_days + review_days > MAX_DAYS:
        raise ValueError(f"Plan en az 1, en çok {MAX_DAYS} gün olabilir.")
    if not 1 <= topic_days <= study_days:
        raise ValueError("Konuların biteceği gün sayısı, çalışma günlerinden fazla olamaz.")
    if not topics:
        raise ValueError("Plan için önce derse kaynak yükleyin; konular çıkınca plan kurulur.")
    ids = [t["id"] for t in topics]
    weakest = [t["id"] for t in sorted(topics, key=lambda t: LEVEL_ORDER.get(t.get("level"), 1))]

    groups = _spread(ids, topic_days)
    days = [("calisma", g) for g in groups]
    per_test = min(4, len(weakest))
    for i in range(study_days - topic_days):
        days.append(("test", [weakest[(i * per_test + k) % len(weakest)] for k in range(per_test)]))
    if review_days:
        days += [("tekrar", g) for g in _spread(weakest, review_days)]
    return [
        {"id": str(uuid.uuid4()), "date": (start + timedelta(days=i)).isoformat(), "kind": kind, "topic_ids": g, "done": False}
        for i, (kind, g) in enumerate(days)
    ]


def catch_up(days: list[dict], today: date) -> tuple[list[dict], dict | None]:
    """Çalışılmadan geçen günlerin konularını kalan günlere dağıtır; (yeni günler, bildirim) döner.

    Konular önce aynı türdeki en boş güne gider. Çalışılmamış konuya çalışma günü kalmadıysa bir test (o da yoksa tekrar)
    günü çalışma gününe çevrilir; böylece konunun notu yine hazırlanır. Hiç gün kalmadıysa bugüne yeni gün eklenir.
    """
    now = today.isoformat()
    missed = [d for d in days if d["date"] < now and not d["done"] and d["kind"] != "bos" and d["topic_ids"]]
    if not missed:
        return days, None
    days = [{**d, "topic_ids": list(d["topic_ids"])} for d in days]
    open_days = [d for d in days if d["date"] >= now and not d["done"] and d["kind"] != "bos"]
    if not open_days:
        # Bugün zaten planda olabilir (boş ya da bitmiş); plan günleri aynı tarihi iki kez taşımaz.
        taken = {d["date"] for d in days}
        at = today
        while at.isoformat() in taken:
            at += timedelta(days=1)
        new = {"id": str(uuid.uuid4()), "date": at.isoformat(), "kind": "calisma", "topic_ids": [], "done": False}
        days.append(new)
        open_days = [new]
    ids = {d["id"] for d in missed}
    kinds = {d["id"]: d["kind"] for d in open_days}  # çevrilen günler hedef seçimini değiştirmesin
    moved: list[str] = []
    for m in missed:
        order = {"calisma": ("calisma", "test", "tekrar"), "test": ("test", "calisma", "tekrar"), "tekrar": ("tekrar", "test", "calisma")}[m["kind"]]
        targets = next(found for k in order if (found := [d for d in open_days if kinds[d["id"]] == k]))
        for t in m["topic_ids"]:
            if t not in moved:
                moved.append(t)
            day = next((d for d in targets if t in d["topic_ids"]), None)
            if day is None:
                day = min(targets, key=lambda d: (len(d["topic_ids"]), d["date"]))
                day["topic_ids"].append(t)
            if m["kind"] == "calisma":
                day["kind"] = "calisma"
    days = [{**d, "kind": "bos", "topic_ids": [], "missed": True} if d["id"] in ids else d for d in days]
    return sorted(days, key=lambda d: d["date"]), {"days": [m["date"] for m in missed], "topics": len(moved)}


def _spread(ids: list[str], n: int) -> list[list[str]]:
    """Listeyi sırasını bozmadan n güne böler; eleman azsa aynı eleman art arda günlere yayılır."""
    if len(ids) >= n:
        return [ids[i * len(ids) // n : (i + 1) * len(ids) // n] for i in range(n)]
    return [[ids[i * len(ids) // n]] for i in range(n)]


def streak(active_days: set[date], today: date) -> int:
    """Bugünden (bugün çalışılmadıysa dünden) geriye kesintisiz çalışılan gün sayısı."""
    day = today if today in active_days else today - timedelta(days=1)
    n = 0
    while day in active_days:
        n += 1
        day -= timedelta(days=1)
    return n


def longest_streak(active_days: set[date]) -> int:
    best = run = 0
    prev = None
    for d in sorted(active_days):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best
