"""Misafir girişi, kişi başı sınır, yeniden deneme, diskten silinen dosya ve web yayını."""

import shutil

from app import main
from app.config import get_settings
from app.db import connect

from .conftest import run_job
from .test_api import register
from .test_qa import _setup_course


def test_guest_accounts_are_separate_and_expire(client, db_url):
    a, b = client.post("/auth/guest").json(), client.post("/auth/guest").json()
    ha, hb = ({"Authorization": f"Bearer {s['token']}"} for s in (a, b))
    course = client.post("/courses", json={"name": "Fizik"}, headers=ha).json()
    assert client.get(f"/courses/{course['id']}", headers=hb).status_code == 404
    # Misafir hesabına şifreyle girilemez
    assert client.post("/auth/login", json={"email": a["user"]["email"], "password": "-"}).status_code in (401, 422)
    with connect(db_url) as c:
        c.execute("update users set created_at = now() - interval '8 days' where email = %s", (a["user"]["email"],))
    with client:  # sunucu açılışı eski misafirleri siler
        pass
    with connect(db_url) as c:
        assert [r["email"] for r in c.execute("select email from users").fetchall()] == [b["user"]["email"]]


def test_daily_limit_per_person(client, monkeypatch):
    monkeypatch.setenv("DAILY_AI_LIMIT", "1")
    monkeypatch.setenv("DAILY_CHAT_LIMIT", "1")
    get_settings.cache_clear()
    h, course = _setup_course(client, monkeypatch)  # yükleme 1 istek sayılır
    assert "hakkın doldu" in run_job(client, h, course["id"], "kart")["error"]
    other = register(client, "baska@ornek.com")
    c2 = client.post("/courses", json={"name": "B"}, headers=other).json()
    from app import qa

    monkeypatch.setattr(qa, "parse", lambda *a, **k: qa.LLMAnswer(parts=[]))
    assert client.post(f"/courses/{c2['id']}/ask", json={"question": "A* nedir?"}, headers=other).status_code == 200
    # Sohbet, hazırlama hakkından ayrı sayılır
    ask = {"json": {"question": "A* nedir?"}, "headers": h}
    assert client.post(f"/courses/{course['id']}/ask", **ask).status_code == 200
    r = client.post(f"/courses/{course['id']}/ask", **ask)
    assert r.status_code == 429 and "soru sorma hakkın" in r.json()["detail"]


def test_interrupted_document_can_be_retried_without_disk(client, monkeypatch, db_url):
    h, course = _setup_course(client, monkeypatch)
    url = f"/courses/{course['id']}"
    doc = client.get(url, headers=h).json()["documents"][0]
    assert client.post(f"/documents/{doc['id']}/retry", headers=h).status_code == 404  # hazır dosya yeniden denenmez
    with connect(db_url) as c:
        c.execute("update documents set status = 'okunuyor'")
        c.execute("delete from topics")
        c.execute("delete from chunks")
    shutil.rmtree(get_settings().upload_dir)
    with client:
        pass
    doc = client.get(url, headers=h).json()["documents"][0]
    assert doc["status"] == "hata" and "yarım" in doc["error"]
    assert client.post(f"/documents/{doc['id']}/retry", headers=h).status_code == 202
    detail = client.get(url, headers=h).json()
    assert detail["documents"][0]["status"] == "hazir"
    assert [t["document_id"] for t in detail["topics"]] == [doc["id"]]
    assert client.get(f"/documents/{doc['id']}/pages/1", headers=h).status_code == 200


def test_web_app_is_served_from_same_address(client, monkeypatch, tmp_path):
    web = tmp_path / "web"
    (web / "_expo").mkdir(parents=True)
    (web / "index.html").write_text("<html>uygulama</html>")
    (web / "_expo" / "a.js").write_text("1")
    (tmp_path / "gizli.txt").write_text("gizli")
    monkeypatch.setenv("WEB_DIR", str(web))
    get_settings.cache_clear()
    assert "uygulama" in client.get("/").text
    assert "uygulama" in client.get("/ders/123").text
    assert "immutable" in client.get("/_expo/a.js").headers["cache-control"]
    assert "gizli" not in client.get("/%2e%2e/gizli.txt").text
    assert client.get("/courses").status_code == 401  # API yolları gölgelenmez


def test_empty_database_is_set_up_on_start(client, db_url):
    import psycopg

    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute("drop schema public cascade; create schema public;")
    with client:
        assert client.post("/auth/guest").status_code == 200


def test_static_web_missing_is_404(client, monkeypatch, tmp_path):
    monkeypatch.setenv("WEB_DIR", str(tmp_path / "yok"))
    get_settings.cache_clear()
    assert client.get("/").status_code == 404
    assert main.app is not None
