"""Günlerin öğrenci istemeden önceden hazırlanması ve takılan işlerin kendini kurtarması."""

import time

import httpx
import pytest

import app.main  # noqa: F401  (modüller birbirini içe aktarır; önce ana modül)
from app import ahead, daily, jobs, llm
from app.config import get_settings
from app.db import connect
from app.llm import LLMError
from tests.conftest import run_job
from tests.test_surum4 import _day, _plan, _solve, calls  # noqa: F401


@pytest.fixture(autouse=True)
def _clean_queue():
    ahead._queue.clear()
    yield
    ahead._queue.clear()


def _get_plan(client, h, cid):
    return client.get(f"/courses/{cid}/plan", headers=h).json()


def test_next_days_are_ready_before_the_student_asks(client, monkeypatch, calls, db_url):  # noqa: F811
    h, cid, p, _ = _plan(client, monkeypatch)
    ids = [d["id"] for d in p["days"]]
    assert cid in ahead._queue and p["ready_day_ids"] == []
    assert ahead.process(cid)
    p = _get_plan(client, h, cid)
    assert p["ready_day_ids"] == ids[: ahead.DAYS]
    n = len(calls)
    assert _day(client, h, cid, ids[0])["pack"]["note"]
    later = _day(client, h, cid, ids[1])
    assert later["locked"] and later["pack"] is None  # hazır ama sırası gelmedi
    # Öğrenci istemediği işler için bildirim almaz; başlanmamış testler geçmişte görünmez
    assert all(j["auto"] for j in client.get("/jobs", headers=h).json()["jobs"])
    assert client.get(f"/courses/{cid}/quizzes", headers=h).json() == []
    assert ahead.process(cid) and len(calls) == n  # hepsi hazırsa istek harcanmaz

    # Gün bitince yanlışların tekrarı anında gelir, arkadan bir gün daha hazırlanır
    ahead._queue.clear()
    _solve(client, h, _day(client, h, cid, ids[0])["pack"]["quiz_id"], wrong=1)
    assert cid in ahead._queue
    n = len(calls)
    pack = _day(client, h, cid, ids[1])["pack"]
    assert pack["note"] and len(pack["review"]) == 1 and pack["review_quiz_id"] and len(calls) == n
    assert _day(client, h, cid, ids[1])["pack"]["review_quiz_id"] == pack["review_quiz_id"]
    assert ahead.process(cid)
    assert _get_plan(client, h, cid)["ready_day_ids"] == ids[1:4]


def test_changed_plan_reuses_prepared_questions(client, monkeypatch, calls, db_url):  # noqa: F811
    h, cid, p, _ = _plan(client, monkeypatch)
    ahead.process(cid)

    def total():
        with connect(db_url) as c:
            return c.execute("select (select count(*) from question_bank) + (select count(*) from questions) as n").fetchone()["n"]

    before, n = total(), len(calls)
    days = p["days"]
    days[0]["topic_ids"], days[2]["topic_ids"] = days[2]["topic_ids"], days[0]["topic_ids"]
    assert days[0]["topic_ids"] != days[2]["topic_ids"]
    client.put(f"/courses/{cid}/plan/days", json={"days": days}, headers=h)
    assert days[0]["id"] not in _get_plan(client, h, cid)["ready_day_ids"]
    assert ahead.process(cid) and len(calls) == n and total() == before
    # Yeni plan kurulunca eski günlerin soruları bankaya döner
    client.post(f"/courses/{cid}/plan", json={"study_days": 2, "review_days": 0, "topic_days": 2, "topic_ids": [d["topic_ids"][0] for d in days[:2]]}, headers=h)
    assert ahead.process(cid) and len(calls) == n and total() == before


def test_quota_error_is_retried_later_without_bothering_student(client, monkeypatch, calls):  # noqa: F811
    h, cid, p, _ = _plan(client, monkeypatch)
    real = daily.parse
    monkeypatch.setattr(daily, "parse", lambda *a, **k: (_ for _ in ()).throw(LLMError("Kota doldu")))
    assert not ahead.process(cid)
    [job] = client.get("/jobs", headers=h).json()["jobs"]
    assert job["auto"] and job["status"] == "hata"
    monkeypatch.setattr(daily, "parse", real)
    assert ahead.process(cid)
    assert {j["status"] for j in client.get("/jobs", headers=h).json()["jobs"]} == {"hazir"}


def test_note_length_change_updates_waiting_notes(client, monkeypatch, calls):  # noqa: F811
    h, cid, p, _ = _plan(client, monkeypatch, note_length="kisa")
    ahead.process(cid)
    first = p["days"][0]["id"]
    quiz_id = _day(client, h, cid, first)["pack"]["quiz_id"]
    client.put(f"/courses/{cid}/plan/note-length", json={"note_length": "uzun"}, headers=h)
    assert ahead._queue[cid]["rewrite"]
    assert ahead.process(cid, rewrite=True)
    pack = _day(client, h, cid, first)["pack"]
    assert pack["length"] == "uzun" and pack["quiz_id"] == quiz_id


def test_worker_prepares_in_background(client, monkeypatch, calls):  # noqa: F811
    with client:
        h, cid, p, _ = _plan(client, monkeypatch)
        for _ in range(100):
            if len(_get_plan(client, h, cid)["ready_day_ids"]) == ahead.DAYS:
                break
            time.sleep(0.1)
        assert len(_get_plan(client, h, cid)["ready_day_ids"]) == ahead.DAYS


def test_job_of_a_dead_server_restarts_by_itself(client, monkeypatch, calls, db_url):  # noqa: F811
    h, cid, p, _ = _plan(client, monkeypatch)
    first = p["days"][0]["id"]
    monkeypatch.setattr(jobs, "run", lambda *a: None)  # yeni sürüm yayınlanırken kapanan sunucu
    client.post(f"/courses/{cid}/jobs", json={"kind": "gun", "params": {"day_id": first}}, headers=h)
    monkeypatch.undo()
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("JWT_SECRET", "test-anahtari-en-az-otuz-iki-karakter-uzunlukta")
    get_settings.cache_clear()
    monkeypatch.setattr(daily, "prepare", lambda *a: None)
    assert client.get("/jobs", headers=h).json()["jobs"][0]["status"] == "suruyor"
    with connect(db_url) as c:
        c.execute("update jobs set beat_at = now() - interval '5 minutes'")
    for _ in range(50):
        if (status := client.get("/jobs", headers=h).json()["jobs"][0]["status"]) != "suruyor":
            break
        time.sleep(0.1)
    assert status == "hazir"


def test_silent_model_is_skipped(monkeypatch):
    class Out(daily.BaseModel):
        x: int

    tried = []

    class Models:
        def generate_content(self, model, **k):
            tried.append(model)
            if len(tried) == 1:
                raise httpx.ReadTimeout("yanıt yok")
            return type("R", (), {"parsed": Out(x=1)})()

    monkeypatch.setattr(llm, "gemini_client", lambda: type("C", (), {"models": Models()})())
    monkeypatch.setattr(llm, "_blocked", {})
    assert llm.parse("a", Out, system="b").x == 1 and len(tried) == 2
    assert llm._blocked[tried[0]] > llm.time.monotonic() + llm.MINUTE_WAIT  # sonraki istekler onu uzun süre atlar


def test_gemini_client_has_a_time_limit(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "deneme")
    get_settings.cache_clear()
    llm.gemini_client.cache_clear()
    client = llm.gemini_client()
    llm.gemini_client.cache_clear()
    get_settings.cache_clear()
    assert client._api_client._http_options.timeout == llm.REQUEST_TIMEOUT * 1000
