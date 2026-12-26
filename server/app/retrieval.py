"""Soruya en yakın metin parçalarını bulur: vektör benzerliği + Türkçe kelime araması."""

from dataclasses import dataclass

import numpy as np
import psycopg

from .embeddings import model_name


@dataclass
class Hit:
    chunk_id: str
    document_id: str
    file_name: str
    page: int
    content: str
    topic_id: str | None


COLS = "c.id, c.document_id, d.file_name, c.page, c.content, c.topic_id from chunks c join documents d on d.id = c.document_id"


def search(conn: psycopg.Connection, course_id: str, user_id: str, question: str, query_vec: list[float] | None, k: int = 8) -> list[Hit]:
    params = {"course": course_id, "user": user_id, "k": k, "text": question, "model": model_name()}
    lists = [
        conn.execute(
            f"""
            select {COLS}, (select replace(plainto_tsquery('turkish', %(text)s)::text, '&', '|')::tsquery as q) s
            where c.course_id = %(course)s and c.user_id = %(user)s and to_tsvector('turkish', c.content) @@ s.q
            order by ts_rank(to_tsvector('turkish', c.content), s.q, 1) desc limit %(k)s
            """,
            params,
        ).fetchall()
    ]
    if query_vec is not None:
        params["vec"] = np.asarray(query_vec, dtype=np.float32)
        lists.append(
            conn.execute(
                f"select {COLS} where c.course_id = %(course)s and c.user_id = %(user)s and c.embedding is not null "
                "and c.embed_model = %(model)s order by c.embedding <=> %(vec)s limit %(k)s",
                params,
            ).fetchall()
        )
    # İki sıralamayı birleştir (reciprocal rank fusion): iki listede de üstte olan parça öne geçer.
    score: dict = {}
    rows: dict = {}
    for found in lists:
        for rank, r in enumerate(found):
            rows[r["id"]] = r
            score[r["id"]] = score.get(r["id"], 0) + 1 / (20 + rank)
    best = sorted(rows, key=lambda i: -score[i])[:k]
    return [
        Hit(str(r["id"]), str(r["document_id"]), r["file_name"], r["page"], r["content"], str(r["topic_id"]) if r["topic_id"] else None)
        for r in (rows[i] for i in best)
    ]
