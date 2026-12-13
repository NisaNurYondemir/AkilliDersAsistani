"""Soruya en yakın metin parçalarını bulur (pgvector kosinüs benzerliği)."""

from dataclasses import dataclass

import numpy as np
import psycopg


@dataclass
class Hit:
    chunk_id: str
    document_id: str
    file_name: str
    page: int
    content: str
    topic_id: str | None
    distance: float


def search(conn: psycopg.Connection, course_id: str, user_id: str, query_vec: list[float], k: int = 5) -> list[Hit]:
    rows = conn.execute(
        """
        select c.id, c.document_id, d.file_name, c.page, c.content, c.topic_id,
               c.embedding <=> %(q)s as distance
        from chunks c join documents d on d.id = c.document_id
        where c.course_id = %(course)s and c.user_id = %(user)s
        order by c.embedding <=> %(q)s
        limit %(k)s
        """,
        {"q": np.asarray(query_vec, dtype=np.float32), "course": course_id, "user": user_id, "k": k},
    ).fetchall()
    return [
        Hit(str(r["id"]), str(r["document_id"]), r["file_name"], r["page"], r["content"],
            str(r["topic_id"]) if r["topic_id"] else None, float(r["distance"]))
        for r in rows
    ]
