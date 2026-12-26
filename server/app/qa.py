"""Sohbet: önce ders kaynaklarından cevap verir, kaynakta olmayanı genel bilgi olarak ayrı işaretler."""

from typing import Literal

from pydantic import BaseModel, Field

from .llm import parse
from .retrieval import Hit

SYSTEM = (
    "Sen öğrencinin sınava hazırlanmasına yardım eden, sabırlı ve bilgili bir özel öğretmensin. Sana öğrencinin ders "
    "kaynaklarından numaralı alıntılar verilir. Cevabı bölümlere ayır ve her bölümün origin alanını doğru doldur:\n"
    "- kaynak: bölümdeki bilgi alıntılarda var. Dayandığı alıntının numarasını ve o alıntıdan AYNEN kopyalanmış kısa bir "
    "ifadeyi citations alanına yaz.\n"
    "- genel: bilgi alıntılarda yok, senin genel bilgin. citations boş olsun.\n"
    "Kaynaklar soruyu cevaplıyorsa onlarla başla; anlamayı kolaylaştıracaksa sonuna genel bilgiyle kısa bir örnek, sezgi "
    "ya da bağlam ekle. Kaynaklarda cevap yoksa genel bilginle doğru ve açık bir cevap ver; kaynakta varmış gibi yapma. "
    "Kaynakta hatalı görünen bir bilgi varsa nazikçe belirt. Emin olmadığın şeyi uydurma, emin olmadığını söyle. Alıntıyı "
    "tekrar etmek yerine kendi cümlelerinle açıkla. Türkçe yaz; soru kısaysa kısa cevap ver, en fazla 5 bölüm kullan."
)


class Citation(BaseModel):
    excerpt: int = Field(description="Dayanılan alıntının numarası, örn. 2")
    quote: str = Field(description="O alıntıdan aynen kopyalanmış 3-15 kelimelik ifade")


class AnswerPart(BaseModel):
    origin: Literal["kaynak", "genel"]
    text: str = Field(description="Cevabın bu bölümü, Türkçe, düz metin")
    citations: list[Citation] = []


class LLMAnswer(BaseModel):
    parts: list[AnswerPart]


class Source(BaseModel):
    document_id: str
    file_name: str
    page: int
    quote: str


class Part(BaseModel):
    origin: Literal["kaynak", "genel"]
    text: str
    sources: list[Source]


class Answer(BaseModel):
    parts: list[Part]


class Turn(BaseModel):
    question: str = Field(max_length=1000)
    answer: str = Field(max_length=6000)


def build_prompt(question: str, hits: list[Hit], course_name: str, history: list[Turn]) -> str:
    excerpts = "\n\n".join(f"[{i}] ({h.file_name}, sayfa {h.page})\n{h.content}" for i, h in enumerate(hits, start=1))
    past = "".join(f"Öğrenci: {t.question}\nSen: {t.answer[:1500]}\n\n" for t in history[-3:])
    return (
        f"Ders: {course_name}\n\nAlıntılar:\n\n{excerpts or '(ilgili alıntı bulunamadı)'}\n\n"
        + (f"Önceki konuşma:\n{past}" if past else "")
        + f"Öğrencinin sorusu: {question}"
    )


def answer(question: str, hits: list[Hit], course_name: str = "", history: list[Turn] | None = None) -> Answer:
    return to_answer(parse(build_prompt(question, hits, course_name, history or []), LLMAnswer, system=SYSTEM, effort="low"), hits)


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def _hit_with_quote(hits: list[Hit], c: Citation) -> Hit:
    """Model alıntı numarasını şaşırdıysa ifadenin gerçekten geçtiği parçayı bulur; öğrenci yanlış sayfaya gitmesin."""
    chosen = hits[c.excerpt - 1]
    quote = _norm(c.quote)
    if not quote or quote in _norm(chosen.content):
        return chosen
    return next((h for h in hits if quote in _norm(h.content)), chosen)


def to_answer(result: LLMAnswer, hits: list[Hit]) -> Answer:
    """Alıntı numaralarını dosya/sayfa bilgisine çevirir. Geçerli kaynağı olmayan bölüm 'genel' sayılır."""
    parts: list[Part] = []
    for p in result.parts:
        sources: list[Source] = []
        seen: set[tuple[str, int]] = set()
        for c in p.citations if p.origin == "kaynak" else []:
            if not 1 <= c.excerpt <= len(hits):
                continue
            h = _hit_with_quote(hits, c)
            if (h.document_id, h.page) in seen:
                continue
            seen.add((h.document_id, h.page))
            sources.append(Source(document_id=h.document_id, file_name=h.file_name, page=h.page, quote=c.quote.strip()))
        if p.text.strip():
            parts.append(Part(origin="kaynak" if sources else "genel", text=p.text.strip(), sources=sources))
    return Answer(parts=parts)
