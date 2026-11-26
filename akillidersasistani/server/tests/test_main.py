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
