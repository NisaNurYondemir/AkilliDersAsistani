"""Sınav tarihine göre günlük çalışma planı ve çalışma serisi hesapları (dil modeli kullanmaz)."""

from dataclasses import dataclass, field
from datetime import date, timedelta

# Zayıf konular plana daha sık girer.
WEIGHTS = {"zayif": 3, "orta": 2, None: 2, "iyi": 1}
LEVEL_ORDER = {"zayif": 0, None: 1, "orta": 2, "iyi": 3}


@dataclass
class PlanDay:
    date: date
    topics: list[dict] = field(default_factory=list)
    cards_due: int = 0
    review_day: bool = False  # sınavdan önceki son gün: genel tekrar

    def as_dict(self, today: date) -> dict:
        return {
            "date": self.date.isoformat(),
            "is_today": self.date == today,
            "topics": self.topics,
            "cards_due": self.cards_due,
            "review_day": self.review_day,
        }


def make_plan(
    today: date,
    exam_date: date,
    topics: list[dict],
    cards_due_by_date: dict[date, int] | None = None,
    per_day: int | None = None,
) -> list[PlanDay]:
    """Bugünden sınavdan önceki güne kadar her gün için konu ve kart planı.

    topics: {"id", "title", "level"} sözlükleri. Konular ağırlıklı sırayla dağıtılır (zayıf 3, orta ve
    hiç çözülmemiş 2, iyi 1); aynı gün aynı konu iki kez gelmez, art arda günlerde aynı konu
    mümkün olduğunca tekrarlanmaz. Sınav 3 gün veya daha uzaktaysa son gün genel tekrardır.
    """
    n_days = (exam_date - today).days
    if n_days <= 0 or not topics:
        return []
    days = [PlanDay(today + timedelta(days=i)) for i in range(n_days)]
    study_days = days[:-1] if n_days >= 3 else days
    if n_days >= 3:
        days[-1].review_day = True
        weakest = sorted(topics, key=lambda t: LEVEL_ORDER.get(t.get("level"), 1))
        days[-1].topics = [_brief(t) for t in weakest if t.get("level") in ("zayif", "orta")][:4] or [_brief(t) for t in weakest[:3]]

    if per_day is None:
        # Zayıf konular tekrar gelebilsin diye konu sayısının 1,5 katı kadar yer aç; günde 1-3 konu.
        slots = -(-len(topics) * 3 // 2)
        per_day = max(1, min(3, -(-slots // len(study_days))))
    per_day = min(per_day, len(topics))

    # Ağırlıklı düzgün sıralama (smooth weighted round robin).
    current = {t["id"]: 0 for t in topics}
    weight = {t["id"]: WEIGHTS.get(t.get("level"), 2) for t in topics}
    total = sum(weight.values())
    by_id = {t["id"]: t for t in topics}
    yesterday: set[str] = set()
    for day in study_days:
        chosen: list[str] = []
        for _ in range(per_day):
            for tid in current:
                current[tid] += weight[tid]
            candidates = [tid for tid in current if tid not in chosen]
            fresh = [tid for tid in candidates if tid not in yesterday]
            pick = max(fresh or candidates, key=lambda tid: current[tid])
            current[pick] -= total
            chosen.append(pick)
        day.topics = [_brief(by_id[tid]) for tid in chosen]
        yesterday = set(chosen)

    # Kartlar: bugün vadesi geçmiş olanların hepsi, sonraki günlerde o gün vadesi gelenler.
    due = cards_due_by_date or {}
    for day in days:
        if day.date == today:
            day.cards_due = sum(n for d, n in due.items() if d <= today)
        else:
            day.cards_due = due.get(day.date, 0)
    return days


def _brief(t: dict) -> dict:
    return {"id": t["id"], "title": t["title"], "level": t.get("level")}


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
