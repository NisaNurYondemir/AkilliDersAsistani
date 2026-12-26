"""Soru bankası: bir Gemini isteğinde fazladan soru üretilir, sonraki testler önce buradan kurulur."""

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from . import quiz as quiz_mod
from .llm import LLMError
from .usage import ai_credit

MIN_BATCH = 12    # bir istekte en az bu kadar soru istenir
MAX_BATCH = 24
ORDER = {"kolay": 0, "orta": 1, "zor": 2}
MIX = "karisik"   # kolaydan zora


def _filter(topic_ids: list[str] | None, difficulty: str) -> tuple[str, dict]:
    sql, params = "", {}
    if topic_ids is not None:
        sql += " and topic_id = any(%(topics)s::uuid[])"
        params["topics"] = topic_ids
    if difficulty != MIX:
        sql += " and difficulty = %(difficulty)s"
        params["difficulty"] = difficulty
    return sql, params


def available(conn: psycopg.Connection, course_id: str, topic_ids: list[str] | None, difficulty: str = MIX) -> int:
    sql, params = _filter(topic_ids, difficulty)
    return conn.execute(f"select count(*) as n from question_bank where course_id = %(course)s{sql}", {**params, "course": course_id}).fetchone()["n"]


def add(conn: psycopg.Connection, course_id: str, user_id: str, questions: list[quiz_mod.QuizQuestion]) -> None:
    with conn.transaction():
        for q in questions:
            conn.execute(
                "insert into question_bank (course_id, user_id, topic_id, chunk_id, stem, options, correct_index, explanation, hint, difficulty) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (course_id, user_id, q.topic_id, q.chunk_id, q.stem, Jsonb(q.options), q.correct_index, q.explanation, q.hint, q.difficulty),
            )


def used_stems(conn: psycopg.Connection, course_id: str) -> list[str]:
    rows = conn.execute(
        "(select q.stem from questions q join quizzes z on z.id = q.quiz_id where z.course_id = %(c)s order by z.created_at desc limit 30) "
        "union all (select stem from question_bank where course_id = %(c)s order by created_at desc limit 20)",
        {"c": course_id},
    ).fetchall()
    return [r["stem"][:160] for r in rows]


def fill(conn: psycopg.Connection, course: dict, user_id: str, topic_ids: list[str] | None, difficulty: str, need: int) -> None:
    """Bankaya en az need soru ekler (tek istek)."""
    course_id = str(course["id"])
    ask = min(MAX_BATCH, max(need, MIN_BATCH))
    excerpts = quiz_mod.pick_excerpts(conn, course_id, user_id, topic_ids, min(ask + 6, 26))
    if not excerpts:
        raise HTTPException(400, "Soru üretecek içerik yok. Önce bu derse PDF veya slayt yükleyin ve işlenmesini bekleyin.")
    with ai_credit(conn, user_id):
        made = quiz_mod.generate(excerpts, ask, course["exam_type"], difficulty=difficulty, avoid=used_stems(conn, course_id))
        if not made:
            raise LLMError("Yapay zeka geçerli soru üretemedi. Lütfen tekrar deneyin.")
    add(conn, course_id, user_id, made)


def ensure(conn: psycopg.Connection, course: dict, user_id: str, topic_ids: list[str] | None, difficulty: str, count: int) -> None:
    """Bankada count soru yoksa üretir. Üretilemezse ve elde en az 3 soru varsa onlarla yetinir."""
    have = available(conn, str(course["id"]), topic_ids, difficulty)
    if have >= count:
        return
    try:
        fill(conn, course, user_id, topic_ids, difficulty, count - have)
    except (LLMError, HTTPException):
        if have < 3:
            raise


def draw(conn: psycopg.Connection, course_id: str, topic_ids: list[str] | None, difficulty: str, count: int) -> list[dict]:
    """Bankadan konulara ve zorluklara dengeli dağılmış soruları alır (alınan soru bankadan çıkar)."""
    sql, params = _filter(topic_ids, difficulty)
    rows = conn.execute(
        f"""
        delete from question_bank where id in (
          select id from (
            select id, row_number() over (partition by topic_id order by by_level, random()) as by_topic from (
              select id, topic_id, row_number() over (partition by topic_id, difficulty order by random()) as by_level
              from question_bank where course_id = %(course)s{sql}
            ) t
          ) t order by by_topic, random() limit %(count)s
        ) returning topic_id, chunk_id, stem, options, correct_index, explanation, hint, difficulty
        """,
        {**params, "course": course_id, "count": count},
    ).fetchall()
    return sorted(rows, key=lambda r: ORDER.get(r["difficulty"], 1))


def create_quiz(
    conn: psycopg.Connection, course_id: str, user_id: str, questions: list[dict], mode: str = "calisma",
    purpose: str = "serbest", day_id: str | None = None,
) -> str:
    with conn.transaction():
        quiz_id = conn.execute(
            "insert into quizzes (course_id, user_id, mode, purpose, day_id) values (%s, %s, %s, %s, %s) returning id",
            (course_id, user_id, mode, purpose, day_id),
        ).fetchone()["id"]
        for i, q in enumerate(questions):
            conn.execute(
                "insert into questions (quiz_id, user_id, topic_id, chunk_id, position, stem, options, correct_index, explanation, hint, difficulty) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (quiz_id, user_id, q["topic_id"], q["chunk_id"], i, q["stem"], Jsonb(q["options"]), q["correct_index"], q["explanation"], q["hint"], q["difficulty"]),
            )
    return str(quiz_id)
