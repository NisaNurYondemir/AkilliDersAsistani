"""Çalışma planı ve çalışma serisi hesapları (dil modeli kullanmaz).

Plan, öğrencinin verdiği üç sayıdan kurulur: kaç gün çalışma ve test, kaç gün tekrar, konular kaç günde bitsin.
Kurulan plan saklanır ve öğrenci günleri elle değiştirebilir.
"""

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
        {"date": (start + timedelta(days=i)).isoformat(), "kind": kind, "topic_ids": g, "done": False}
        for i, (kind, g) in enumerate(days)
    ]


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
