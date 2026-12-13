import os
from pathlib import Path

import pytest

from app.config import get_settings
from app.db import connect

SCHEMAS = sorted((Path(__file__).resolve().parents[2] / "db" / "init").glob("*.sql"))
TEST_DB = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def db_url():
    """Testler için boş bir veritabanı. TEST_DATABASE_URL yoksa test atlanır."""
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL ayarlı değil")
    import psycopg

    with psycopg.connect(TEST_DB, autocommit=True) as c:
        c.execute("drop schema public cascade; create schema public;")
        for f in SCHEMAS:
            c.execute(f.read_text(encoding="utf-8"))
    return TEST_DB


@pytest.fixture
def client(db_url, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("JWT_SECRET", "test-anahtari-en-az-otuz-iki-karakter-uzunlukta")
    get_settings.cache_clear()
    from app.main import app

    yield TestClient(app)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_real_flashcards(monkeypatch):
    """Yükleme sonrası kart üretimi testlerde gerçek modele gitmesin."""
    from app import flashcards

    monkeypatch.setattr(flashcards, "generate_cards", lambda groups: [])
    monkeypatch.setattr(flashcards, "BATCH_PAUSE", 0)
