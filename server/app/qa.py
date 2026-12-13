"""Kaynaklı soru cevap: cevap yalnızca bulunan parçalardan yazılır, her bölüm kaynak sayfasını taşır."""

from pydantic import BaseModel, Field

from .llm import parse
from .retrieval import Hit

SYSTEM = (
    "Sen öğrencilere ders materyalinden cevap veren bir çalışma asistanısın. "
    "YALNIZCA verilen numaralı alıntılardaki bilgiyi kullan; kendi bilgini ekleme. "
    "Cevabı Türkçe, açık ve sınav hazırlığına uygun yaz. Cevabı 1-4 bölüme ayır; "
    "her bölüm, dayandığı alıntıların numarasını ve o alıntıdan AYNEN kopyalanmış kısa bir ifadeyi taşısın. "
    "Alıntılarda soruya cevap yoksa found=false döndür ve parts boş olsun."
)

# Bu değerin üstündeki uzaklıklar (kosinüs) soruyla ilgisiz kabul edilir.
MAX_DISTANCE = 0.75


class Citation(BaseModel):
    excerpt: int = Field(description="Dayanılan alıntının numarası, örn. 2")
    quote: str = Field(description="O alıntıdan aynen kopyalanmış 3-15 kelimelik ifade")


class AnswerPart(BaseModel):
    text: str = Field(description="Cevabın bu bölümü, Türkçe")
    citations: list[Citation]


class LLMAnswer(BaseModel):
    found: bool
    parts: list[AnswerPart]


class Source(BaseModel):
    document_id: str
    file_name: str
    page: int
    quote: str


class Part(BaseModel):
    text: str
    sources: list[Source]


class Answer(BaseModel):
    found: bool
    parts: list[Part]


NOT_FOUND = Answer(found=False, parts=[])


def build_prompt(question: str, hits: list[Hit]) -> str:
    excerpts = "\n\n".join(
        f"[{i}] ({h.file_name}, sayfa {h.page})\n{h.content}" for i, h in enumerate(hits, start=1)
    )
    return f"Alıntılar:\n\n{excerpts}\n\nÖğrencinin sorusu: {question}"


def answer(question: str, hits: list[Hit]) -> Answer:
    hits = [h for h in hits if h.distance <= MAX_DISTANCE]
    if not hits:
        return NOT_FOUND
    result = parse(build_prompt(question, hits), LLMAnswer, system=SYSTEM, effort="medium")
    return to_answer(result, hits)


def to_answer(result: LLMAnswer, hits: list[Hit]) -> Answer:
    """Model çıktısındaki alıntı numaralarını gerçek dosya/sayfa bilgisine çevirir; geçersizleri atar."""
    if not result.found:
        return NOT_FOUND
    parts: list[Part] = []
    for p in result.parts:
        sources: list[Source] = []
        seen: set[tuple[str, int]] = set()
        for c in p.citations:
            if not 1 <= c.excerpt <= len(hits):
                continue
            h = hits[c.excerpt - 1]
            key = (h.document_id, h.page)
            if key in seen:
                continue
            seen.add(key)
            sources.append(Source(document_id=h.document_id, file_name=h.file_name, page=h.page, quote=c.quote.strip()))
        if p.text.strip():
            parts.append(Part(text=p.text.strip(), sources=sources))
    if not parts:
        return NOT_FOUND
    return Answer(found=True, parts=parts)
