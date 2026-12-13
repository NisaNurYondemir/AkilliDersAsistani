from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from .config import get_settings


@contextmanager
def connect(url: str | None = None) -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(url or get_settings().database_url, row_factory=dict_row, autocommit=True)
    try:
        register_vector(conn)
        yield conn
    finally:
        conn.close()


def get_conn() -> Iterator[psycopg.Connection]:
    """FastAPI bağımlılığı: istek başına bir bağlantı."""
    with connect() as conn:
        yield conn
