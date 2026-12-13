"""Ders materyalinden çoktan seçmeli soru üretimi."""

import random
import re
from dataclasses import dataclass

import psycopg
from pydantic import BaseModel, Field

from .llm import parse

LETTERS = "ABCDE"


def option_count(exam_type: str) -> int:
    return 5 if exam_type == "yks" else 4


SYSTEM = (
    "Sen deneyimli bir sınav hazırlayıcısısın. Verilen numaralı ders alıntılarından Türkçe, "
    "çoktan seçmeli sorular yazarsın. Kurallar: her sorunun tek bir doğru cevabı olur ve bu cevap "
    "YALNIZCA dayandığı alıntıdan çıkarılabilir; çeldiriciler makul ama açıkça yanlış olur; "
    "\"hepsi\", \"hiçbiri\" gibi şıklar kullanma; şıkların başına harf yazma; soru kökü kısa ve net olur; "
    "açıklama, doğru cevabın neden doğru olduğunu alıntıya dayanarak 1-2 cümlede söyler. "
    "Soruları farklı alıntılara ve farklı alt konulara yay; aynı bilgiyi iki kez sorma."
)


class GenQuestion(BaseModel):
    excerpt: int = Field(description="Sorunun dayandığı alıntı numarası")
    stem: str = Field(description="Soru kökü")
    options: list[str] = Field(description="Şıklar, harfsiz")
    correct_index: int = Field(description="Doğru şıkkın 0'dan başlayan sırası")
    explanation: str


class GenQuiz(BaseModel):
    questions: list[GenQuestion]


@dataclass
class Excerpt:
    chunk_id: str
    topic_id: str | None
    page: int
    content: str


@dataclass
class QuizQuestion:
    chunk_id: str
    topic_id: str | None
    stem: str
    options: list[str]
    correct_index: int
    explanation: str


def pick_excerpts(conn: psycopg.Connection, course_id: str, user_id: str, topic_ids: list[str] | None, n: int) -> list[Excerpt]:
    """Konulara dengeli dağılmış, rastgele n parça seçer."""
    params: dict = {"course": course_id, "user": user_id, "n": n}
    topic_filter = ""
    if topic_ids:
        topic_filter = "and c.topic_id = any(%(topics)s::uuid[])"
        params["topics"] = topic_ids
    rows = conn.execute(
        f"""
        select id, topic_id, page, content from (
          select c.id, c.topic_id, c.page, c.content,
                 row_number() over (partition by c.topic_id order by random()) as rn
          from chunks c
          where c.course_id = %(course)s and c.user_id = %(user)s and length(c.content) > 40 {topic_filter}
        ) t order by rn, random() limit %(n)s
        """,
        params,
    ).fetchall()
    return [Excerpt(str(r["id"]), str(r["topic_id"]) if r["topic_id"] else None, r["page"], r["content"]) for r in rows]


def build_prompt(excerpts: list[Excerpt], count: int, n_options: int, exam_type: str) -> str:
    style = "YKS (lise) sınavı tarzında" if exam_type == "yks" else "üniversite ara sınav / final tarzında"
    body = "\n\n".join(f"[{i}] (sayfa {e.page})\n{e.content}" for i, e in enumerate(excerpts, start=1))
    return (
        f"Alıntılar:\n\n{body}\n\n"
        f"Bu alıntılardan {style} {count} soru yaz. Her soruda TAM OLARAK {n_options} şık olsun."
    )


_LETTER = re.compile(r"^\s*[A-Ea-e]\s*[\)\.:-]\s+")


def _strip_letter(option: str) -> str:
    return _LETTER.sub("", option.strip(), count=1).strip()


def validate(gen: GenQuiz, excerpts: list[Excerpt], n_options: int, rng: random.Random) -> list[QuizQuestion]:
    out: list[QuizQuestion] = []
    seen_stems: set[str] = set()
    for q in gen.questions:
        options = [_strip_letter(o) for o in q.options]
        stem = q.stem.strip()
        if not 1 <= q.excerpt <= len(excerpts):
            continue
        if len(options) != n_options or len({o.lower() for o in options}) != n_options or not all(options):
            continue
        if not 0 <= q.correct_index < n_options or not stem or stem.lower() in seen_stems:
            continue
        seen_stems.add(stem.lower())
        # Doğru cevabın hep aynı yerde olmaması için şıkları karıştır.
        order = list(range(n_options))
        rng.shuffle(order)
        shuffled = [options[i] for i in order]
        e = excerpts[q.excerpt - 1]
        out.append(QuizQuestion(e.chunk_id, e.topic_id, stem, shuffled, order.index(q.correct_index), q.explanation.strip()))
    return out


def generate(excerpts: list[Excerpt], count: int, exam_type: str, rng: random.Random | None = None) -> list[QuizQuestion]:
    n_options = option_count(exam_type)
    # Bazı sorular doğrulamadan geçemeyebilir; biraz fazla iste.
    ask = count + max(2, count // 5)
    gen = parse(build_prompt(excerpts, ask, n_options, exam_type), GenQuiz, system=SYSTEM, effort="medium")
    return validate(gen, excerpts, n_options, rng or random.Random())[:count]
