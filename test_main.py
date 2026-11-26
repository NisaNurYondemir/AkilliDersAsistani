from fastapi.testclient import TestClient

from app.auth import User, get_current_user
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"durum": "çalışıyor"}


def test_me_requires_login():
    r = client.get("/me")
    assert r.status_code == 401


def test_me_returns_user():
    app.dependency_overrides[get_current_user] = lambda: User(id="u1", email="a@b.c")
    try:
        r = client.get("/me", headers={"Authorization": "Bearer x"})
        assert r.json() == {"id": "u1", "email": "a@b.c"}
    finally:
        app.dependency_overrides.clear()


def test_process_rejects_other_users_document():
    from app.main import get_store

    class Store:
        def get_document(self, doc_id, user_id):
            return None

    app.dependency_overrides[get_current_user] = lambda: User(id="u1", email=None)
    app.dependency_overrides[get_store] = lambda: Store()
    try:
        r = client.post("/documents/baskasinin/process", headers={"Authorization": "Bearer x"})
        assert r.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_process_starts_background_job(monkeypatch):
    from app import main
    from app.ingest import DocumentRow

    doc = DocumentRow("d1", "c1", "u1", "a.pdf", "u1/c1/a.pdf")
    calls = []

    class Store:
        def get_document(self, doc_id, user_id):
            return doc if user_id == "u1" else None

    monkeypatch.setattr(main, "process_document", lambda *a: calls.append(a))
    monkeypatch.setattr(main, "get_embedder", lambda: "emb")
    app.dependency_overrides[get_current_user] = lambda: User(id="u1", email=None)
    app.dependency_overrides[main.get_store] = lambda: Store()
    try:
        r = client.post("/documents/d1/process", headers={"Authorization": "Bearer x"})
        assert r.status_code == 202
        assert calls and calls[0][0] is doc
    finally:
        app.dependency_overrides.clear()
