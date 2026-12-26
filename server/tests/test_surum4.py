"""Günlük akış: not → "Okudum" → test, önceki yanlışların tekrarı, ipucu, eksik gün, bildirim, arka plan işleri."""

from datetime import date, datetime, timedelta, timezone

import pytest
from psycopg.types.json import Jsonb

from app import daily, plan, push, quiz
from app.config import get_settings
from app.db import connect
from app.llm import LLMError
from app.quiz import GenQuestion

from .conftest import SCHEMAS, make_quiz, run_job
from .test_api import register
from .test_qa import _setup_course
from .test_quiz import _correct, _fake_generate
from .test_surum2 import _two_topic_course

LEVELS = ["zor", "kolay", "orta"]


def _question(i, excerpt=1):
    return GenQuestion(
        excerpt=excerpt, stem=f"Not sorusu {i}?", options=[f"doğru {i}"] + [f"yanlış {i}-{k}" for k in range(3)], correct_index=0,
        explanation="Çünkü öyle.", hint=f"İpucu {i}", difficulty=LEVELS[i % 3],
    )


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(prompt, schema, **k):
        seen.append(prompt)
        n = prompt.count("### Konu ")
        excerpts = prompt.count("] (sayfa ")
        return daily.DayContent(
            sections=[daily.NoteSection(topic=i, text=f"Not metni {i}", extra="Örnek", brief=f"Öz {i}") for i in range(1, n + 1)],
            questions=[_question(len(seen) * 100 + i, 1 + i % excerpts) for i in range(9)],
        )

    monkeypatch.setattr(daily, "parse", fake)
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    return seen


def _plan(client, monkeypatch, **body):
    h, _ = _setup_course(client, monkeypatch)
    cid, detail = _two_topic_course(client, monkeypatch, h)
    p = client.post(f"/courses/{cid}/plan", json={"study_days": 4, "review_days": 1, "topic_days": 4, **body}, headers=h).json()
    return h, cid, p, detail


def _day(client, h, cid, day_id):
    return client.get(f"/courses/{cid}/plan/days/{day_id}", headers=h).json()


def _solve(client, h, quiz_id, wrong=0, hints=0):
    z = client.get(f"/quizzes/{quiz_id}", headers=h).json()
    for i, q in enumerate(z["questions"]):
        if i < hints:
            assert client.post(f"/quizzes/{quiz_id}/questions/{q['id']}/hint", headers=h).json()["hint"].startswith("İpucu")
        pick = _correct(q)
        client.post(f"/quizzes/{quiz_id}/questions/{q['id']}/answer", json={"chosen_index": (pick + 1) % 4 if i < wrong else pick}, headers=h)
    return client.post(f"/quizzes/{quiz_id}/finish", headers=h)


def test_day_flow_review_and_working_ahead(client, monkeypatch, calls):
    h, cid, p, _ = _plan(client, monkeypatch, note_length="kisa")
    first, second = p["days"][0]["id"], p["days"][1]["id"]
    assert p["current_day_id"] == first and p["settings"]["note_length"] == "kisa"
    d = _day(client, h, cid, first)
    assert d["pack"] is None and not d["locked"]
    assert _day(client, h, cid, second)["locked"]
    assert "sırayla" in run_job(client, h, cid, "gun", day_id=second)["error"]

    assert run_job(client, h, cid, "gun", day_id=first)["status"] == "hazir"
    assert "2-3 cümle" in calls[0] and len(calls) == 1  # not ve test tek istekte
    pack = _day(client, h, cid, first)["pack"]
    assert pack["note"][0]["text"] == "Not metni 1" and pack["note"][0]["page"] and pack["review"] is None and not pack["read"]
    client.post(f"/courses/{cid}/plan/days/{first}/read", headers=h)
    assert _day(client, h, cid, first)["pack"]["read"]

    # Sorular kolaydan zora; yarım bırakılan test günü tamamlamaz
    z = client.get(f"/quizzes/{pack['quiz_id']}", headers=h).json()
    order = [{"kolay": 0, "orta": 1, "zor": 2}[q["difficulty"]] for q in z["questions"]]
    assert order == sorted(order) and len(set(order)) == 3
    assert z["purpose"] == "gun" and z["questions"][0]["has_hint"] and z["questions"][0]["hint"] is None
    assert client.post(f"/quizzes/{pack['quiz_id']}/finish", headers=h).status_code == 409

    assert _solve(client, h, pack["quiz_id"], hints=1).status_code == 200  # hepsi doğru ama birinde ipucu
    p = client.get(f"/courses/{cid}/plan", headers=h).json()
    assert p["days"][0]["done"] and p["current_day_id"] == second

    # Aynı gün içinde sonraki güne geçilir; ipucu alınan sorunun konusu tekrara girer
    assert run_job(client, h, cid, "gun", day_id=second)["status"] == "hazir"
    pack = _day(client, h, cid, second)["pack"]
    assert len(pack["review"]) == 1 and pack["review"][0]["brief"] == "Öz 1"
    r = client.get(f"/quizzes/{pack['review_quiz_id']}", headers=h).json()
    assert r["purpose"] == "tekrar" and {q["topic_title"] for q in r["questions"]} == {pack["review"][0]["title"]}
    assert _solve(client, h, pack["review_quiz_id"]).status_code == 200
    assert _solve(client, h, pack["quiz_id"]).status_code == 200

    # Tekrar edilen konu ve hatasız gün sonraki güne taşınmaz
    third = p["days"][2]["id"]
    run_job(client, h, cid, "gun", day_id=third)
    assert _day(client, h, cid, third)["pack"]["review"] is None


def test_wrong_answers_are_reviewed_even_without_quota(client, monkeypatch, calls, db_url):
    h, cid, p, _ = _plan(client, monkeypatch, study_days=2, topic_days=1, review_days=0)
    first, second = (d["id"] for d in p["days"])
    run_job(client, h, cid, "gun", day_id=first)
    _solve(client, h, _day(client, h, cid, first)["pack"]["quiz_id"], wrong=2)
    with connect(db_url) as c:
        # Günün testi bankadan kurulabilsin, tekrar için soru kalmasın
        c.execute("delete from question_bank")

    def boom(*a, **k):
        raise LLMError("Kota doldu")

    real = daily.bank.ensure
    monkeypatch.setattr(daily.bank, "ensure", lambda conn, course, user, ids, diff, n: real(conn, course, user, ids, diff, n) if not any("tekrar" in x for x in state) else boom())
    state = []
    build = daily._build_review
    monkeypatch.setattr(daily, "_build_review", lambda *a: (state.append("tekrar"), build(*a))[1])
    with connect(db_url) as c:
        c.execute("delete from question_bank")
    assert run_job(client, h, cid, "gun", day_id=second)["status"] == "hazir"
    pack = _day(client, h, cid, second)["pack"]
    z = client.get(f"/quizzes/{pack['review_quiz_id']}", headers=h).json()
    assert len(z["questions"]) == 2 and all(q["stem"].startswith("Not sorusu") for q in z["questions"])


def test_note_length_change_keeps_test_and_failed_request_is_refunded(client, monkeypatch, calls):
    monkeypatch.setenv("DAILY_AI_LIMIT", "50")
    get_settings.cache_clear()
    h, cid, p, _ = _plan(client, monkeypatch)
    first = p["days"][0]["id"]
    run_job(client, h, cid, "gun", day_id=first)
    before = _day(client, h, cid, first)["pack"]
    run_job(client, h, cid, "gun", day_id=first, length="uzun")
    after = _day(client, h, cid, first)["pack"]
    assert after["length"] == "uzun" and after["quiz_id"] == before["quiz_id"] and "10-14 cümle" in calls[-1]
    n = len(calls)
    run_job(client, h, cid, "gun", day_id=first, length="orta")  # saklanan not yeniden üretilmez
    assert len(calls) == n

    used = client.get("/jobs", headers=h).json()["usage"]["used"]

    def boom(*a, **k):
        raise LLMError("Kota doldu")

    monkeypatch.setattr(daily, "parse", boom)
    assert run_job(client, h, cid, "gun", day_id=first, length="kisa")["error"] == "Kota doldu"
    assert client.get("/jobs", headers=h).json()["usage"]["used"] == used


def test_question_bank_saves_requests(client, monkeypatch):
    made = []

    def gen(excerpts, count, exam_type, rng=None, **kw):
        made.append(count)
        return _fake_generate(excerpts, count, exam_type)

    monkeypatch.setattr(quiz, "generate", gen)
    h, course = _setup_course(client, monkeypatch)
    a, b = (make_quiz(client, h, course["id"], count=5) for _ in range(2))
    assert made == [12] and not {q["stem"] for q in a["questions"]} & {q["stem"] for q in b["questions"]}


def test_catch_up_spreads_missed_topics():
    def day(n, kind="calisma", topics=(), done=False):
        return {"id": f"d{n}", "date": f"2026-12-{n:02}", "kind": kind, "topic_ids": list(topics), "done": done}

    days = [day(1, topics="a", done=True), day(2, topics="bcd"), day(3, "bos"), day(4, topics="e"), day(5, topics="f"), day(6, "tekrar", "abcdef")]
    same, notice = plan.catch_up(days, date(2026, 12, 2))
    assert notice is None and same == days  # bugün henüz kaçmadı
    out, notice = plan.catch_up(days, date(2026, 12, 4))
    assert notice == {"days": ["2026-12-02"], "topics": 3}
    assert out[1]["missed"] and out[1]["kind"] == "bos"
    assert [d["topic_ids"] for d in out[3:5]] == [["e", "b", "d"], ["f", "c"]] and len(out[5]["topic_ids"]) == 6
    assert plan.catch_up(out, date(2026, 12, 4))[1] is None
    # Çalışma günü kalmadıysa test günü çalışma gününe çevrilir, konunun notu kaybolmaz
    out, _ = plan.catch_up([day(1, topics="ab"), day(2, "test", "a"), day(3, "test", "c"), day(4, "tekrar", "abc")], date(2026, 12, 2))
    assert [(d["kind"], d["topic_ids"]) for d in out[1:]] == [("calisma", ["a", "b"]), ("test", ["c"]), ("tekrar", ["a", "b", "c"])]
    # Kalan gün yoksa bugüne gün eklenir
    out, notice = plan.catch_up(days[:2], date(2026, 12, 9))
    assert out[-1]["date"] == "2026-12-09" and out[-1]["topic_ids"] == ["b", "c", "d"]


def test_missed_day_is_reported_and_old_plan_gets_ids(client, monkeypatch, db_url):
    h, cid, p, _ = _plan(client, monkeypatch)
    old = [{k: v for k, v in d.items() if k != "id"} for d in p["days"]]  # önceki sürümün biçimi
    for d in old:
        d["date"] = (date.fromisoformat(d["date"]) - timedelta(days=2)).isoformat()
    with connect(db_url) as c:
        c.execute("update study_plans set days = %s, settings = settings - 'note_length'", (Jsonb(old),))
    p = client.get(f"/courses/{cid}/plan", headers=h).json()
    assert len(p["notice"]["days"]) == 2 and p["days"][0]["missed"] and all(d["id"] for d in p["days"])
    assert p["settings"]["note_length"] == "orta"
    again = client.get(f"/courses/{cid}/plan", headers=h).json()
    assert again["days"] == p["days"] and again["notice"]
    client.post(f"/courses/{cid}/plan/notice/dismiss", headers=h)
    assert client.get(f"/courses/{cid}/plan", headers=h).json()["notice"] is None


def test_interrupted_job_can_be_retried_and_is_private(client, monkeypatch, db_url):
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    h, course = _setup_course(client, monkeypatch)
    job = run_job(client, h, course["id"], "test", count=5)
    with connect(db_url) as c:
        c.execute("update jobs set status = 'suruyor', result = null")
    # Aynı istek sürerken ikincisi başlamaz
    assert client.post(f"/courses/{course['id']}/jobs", json={"kind": "test", "params": {"count": 5}}, headers=h).json()["id"] == job["id"]
    with client:
        pass
    j = client.get("/jobs", headers=h).json()["jobs"][0]
    assert j["status"] == "hata" and "yarım" in j["error"]
    other = register(client, "baska@ornek.com")
    assert client.get("/jobs", headers=other).json()["jobs"] == []
    assert client.post(f"/jobs/{job['id']}/retry", headers=other).status_code == 404
    client.post(f"/jobs/{job['id']}/retry", headers=h)
    assert client.get("/jobs", headers=h).json()["jobs"][0]["status"] == "hazir"
    client.post(f"/jobs/{job['id']}/dismiss", headers=h)
    assert client.get("/jobs", headers=h).json()["jobs"] == []
    assert client.post(f"/courses/{course['id']}/jobs", json={"kind": "test", "params": {"count": 7}}, headers=h).status_code == 400


def test_push_reminder_at_chosen_hour(client, monkeypatch, db_url):
    h, cid, p, _ = _plan(client, monkeypatch)
    assert len(client.get("/push/key", headers=h).json()["key"]) == 87
    sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "x", "auth": "y"}, "hour": 19, "tz": 180}
    assert client.post("/push/subscribe", json={**sub, "endpoint": "https://localhost/x"}, headers=h).status_code == 400
    assert client.post("/push/subscribe", json={**sub, "endpoint": "https://fcm.googleapis.com.kotu.com/x"}, headers=h).status_code == 400
    assert client.post("/push/subscribe", json=sub, headers=h).status_code == 200
    sent = []
    monkeypatch.setattr(push, "send", lambda endpoint, keys, payload, vapid: sent.append(payload) or 201)
    day = date.fromisoformat(p["today"]) + timedelta(days=1)
    at = datetime(day.year, day.month, day.day, 16, 0, tzinfo=timezone.utc)  # Türkiye'de 19.00
    assert push.tick(at - timedelta(minutes=5), db_url) == 0
    assert push.tick(at, db_url) == 1 and push.tick(at + timedelta(minutes=1), db_url) == 0
    assert sent[0]["url"] == f"/ders/{cid}/bugun" and "İkinci" in sent[0]["body"]
    monkeypatch.setattr(push, "send", lambda *a: 410)  # tarayıcı izni kaldırmış
    push.tick(at + timedelta(days=1), db_url)
    with connect(db_url) as c:
        assert c.execute("select count(*) as n from push_subscriptions").fetchone()["n"] == 0


def test_migration_keeps_old_summaries_and_is_repeatable(client, monkeypatch, db_url):
    h, course = _setup_course(client, monkeypatch)
    doc = client.get(f"/courses/{course['id']}", headers=h).json()["documents"][0]
    content = {"course": "", "summary": "Eski özet", "sections": [], "key_points": [{"text": "x", "page": 2}], "concepts": []}
    with connect(db_url) as c:
        c.execute("insert into summaries (document_id, user_id, content) select id, user_id, %s from documents", (Jsonb(content),))
        for _ in range(2):
            for f in SCHEMAS[1:]:
                c.execute(f.read_text(encoding="utf-8"))
    [s] = client.get(f"/courses/{course['id']}/summaries", headers=h).json()
    full = client.get(f"/summaries/{s['id']}", headers=h).json()["summary"]
    assert full["summary"] == "Eski özet" and full["key_points"][0]["document_id"] == doc["id"]
