"""ingest.Store arayüzünün PostgreSQL + disk ile gerçeklenmesi.

Arka plan işi isteğin bağlantısından uzun yaşadığı için her işlem kendi bağlantısını açar.
"""

from pathlib import Path

import numpy as np

from .db import connect
from .embeddings import model_name
from .ingest import DocumentRow


def read_file(conn, upload_dir: Path, storage_path: str) -> bytes:
    """Dosyayı diskten, disk silinmişse (ücretsiz barındırma yeniden başlayınca silinir) veritabanından okur."""
    path = upload_dir / storage_path
    if not path.exists():
        row = conn.execute(
            "select f.data from files f join documents d on d.id = f.document_id where d.storage_path = %s", (storage_path,)
        ).fetchone()
        if row is None:
            raise FileNotFoundError(storage_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(row["data"])
    return path.read_bytes()


class PgStore:
    def __init__(self, database_url: str, upload_dir: Path) -> None:
        self.url = database_url
        self.upload_dir = upload_dir

    def download(self, storage_path: str) -> bytes:
        with connect(self.url) as c:
            return read_file(c, self.upload_dir, storage_path)

    def set_status(self, doc_id, status, error=None, page_count=None, note=None):
        with connect(self.url) as c:
            c.execute(
                "update documents set status = %s, error = %s, note = %s, page_count = coalesce(%s, page_count) where id = %s",
                (status, error, note, page_count, doc_id),
            )

    def next_topic_position(self, course_id: str) -> int:
        with connect(self.url) as c:
            row = c.execute("select coalesce(max(position) + 1, 0) as p from topics where course_id = %s", (course_id,)).fetchone()
            return row["p"]

    def insert_topics(self, doc: DocumentRow, titles: list[str], start_position: int) -> list[str]:
        ids = []
        with connect(self.url) as c:
            for i, title in enumerate(titles):
                row = c.execute(
                    "insert into topics (course_id, user_id, title, position) values (%s, %s, %s, %s) returning id",
                    (doc.course_id, doc.user_id, title, start_position + i),
                ).fetchone()
                ids.append(str(row["id"]))
        return ids

    def insert_chunks(self, rows: list[dict]) -> None:
        with connect(self.url) as c, c.cursor() as cur:
            cur.executemany(
                "insert into chunks (document_id, course_id, user_id, topic_id, page, content, ocr, embedding, embed_model) "
                "values (%(document_id)s, %(course_id)s, %(user_id)s, %(topic_id)s, %(page)s, %(content)s, %(ocr)s, %(embedding)s, %(model)s)",
                [
                    {
                        "ocr": False,
                        **r,
                        "embedding": None if r["embedding"] is None else np.asarray(r["embedding"], dtype=np.float32),
                        "model": model_name(),
                    }
                    for r in rows
                ],
            )
