"""Ders materyalinden konu başlıkları çıkarır ve sayfaları konulara bağlar."""

from pydantic import BaseModel, Field

from .extract import Page
from .llm import parse

SYSTEM = (
    "Sen bir ders materyalini inceleyip sınav hazırlığı için konu başlıklarına ayıran bir "
    "eğitim asistanısın. Başlıkları Türkçe, kısa (en fazla 6 kelime) ve öğrencinin tanıyacağı "
    "terimlerle yaz. 'Giriş', 'Özet', 'Kaynakça' gibi içerik söylemeyen başlıklar kullanma. Her sayfayı en uygun tek konuya bağla; içeriği olmayan sayfaları atla."
)


class Topic(BaseModel):
    title: str = Field(description="Konu başlığı, Türkçe, en fazla 6 kelime")
    pages: list[int] = Field(description="Bu konuyu işleyen sayfa numaraları")


class TopicList(BaseModel):
    topics: list[Topic]


def _overview(pages: list[Page], per_page: int, budget: int) -> str:
    parts, used = [], 0
    for p in pages:
        if not p.text:
            continue
        snippet = p.text[:per_page]
        if used + len(snippet) > budget:
            break
        parts.append(f"[Sayfa {p.number}]\n{snippet}")
        used += len(snippet)
    return "\n\n".join(parts)


def extract_topics(pages: list[Page], file_name: str) -> list[Topic]:
    per_page = 800 if len(pages) <= 100 else 400
    prompt = (
        f"Aşağıda '{file_name}' dosyasının sayfalarından kesitler var. "
        "Materyali uzunluğuna göre 3 ile 12 arası konuya ayır ve her konunun hangi sayfalarda işlendiğini ver.\n\n"
        + _overview(pages, per_page=per_page, budget=150_000)
    )
    result = parse(prompt, TopicList, system=SYSTEM, effort="low")
    valid = {p.number for p in pages}
    topics = []
    for t in result.topics:
        title = t.title.strip()
        page_list = sorted({n for n in t.pages if n in valid})
        if title:
            topics.append(Topic(title=title, pages=page_list))
    return topics


def page_topic_map(topics: list[Topic]) -> dict[int, int]:
    """Sayfa numarası -> konu sırası. Bir sayfa birden çok konuda geçerse ilki kazanır."""
    mapping: dict[int, int] = {}
    for i, t in enumerate(topics):
        for n in t.pages:
            mapping.setdefault(n, i)
    return mapping
