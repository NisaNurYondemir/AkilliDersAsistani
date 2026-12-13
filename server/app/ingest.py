"""Yükleme hattı: dosyayı indir, metni çıkar, parçala, vektöre çevir, konuları bul, kaydet."""

import logging
from dataclasses import dataclass
from typing import Callable, Protocol

from .chunking import chunk_pages
from .embeddings import Embedder
from .extract import Page, UnsupportedFile, extract_pages, needs_ocr
from .llm import LLMError
from .ocr import OcrUnavailable, ocr_pages
from .topics import Topic, page_topic_map

log = logging.getLogger(__name__)


@dataclass
class DocumentRow:
    id: str
    course_id: str
    user_id: str
    file_name: str
    storage_path: str


class Store(Protocol):
    def download(self, storage_path: str) -> bytes: ...
    def set_status(
        self, doc_id: str, status: str, error: str | None = None, page_count: int | None = None, note: str | None = None
    ) -> None: ...
    def next_topic_position(self, course_id: str) -> int: ...
    def insert_topics(self, doc: DocumentRow, titles: list[str], start_position: int) -> list[str]: ...
    def insert_chunks(self, rows: list[dict]) -> None: ...


TopicFn = Callable[[list[Page], str], list[Topic]]
OcrFn = Callable[..., dict[int, str]]


def _run_ocr(doc: DocumentRow, store: Store, data: bytes, pages: list[Page], ocr_fn: OcrFn) -> None:
    """Metni olmayan ya da taranmış görünen PDF sayfalarını OCR ile okur."""
    numbers = needs_ocr(pages)
    if not numbers or not doc.file_name.lower().endswith(".pdf"):
        return
    total = len(numbers)
    store.set_status(doc.id, "okunuyor", page_count=len(pages), note=f"Taranmış sayfalar okunuyor: 0/{total}")

    def progress(done: int, all_: int) -> None:
        if done == all_ or done % 5 == 0:
            store.set_status(doc.id, "okunuyor", note=f"Taranmış sayfalar okunuyor: {done}/{all_}")

    texts = ocr_fn(data, numbers, progress)
    by_number = {p.number: p for p in pages}
    for n, text in texts.items():
        page = by_number[n]
        # OCR tüm sayfayı okur; mevcut az metinden uzunsa onu kullan.
        if len(text) > len(page.text):
            page.text, page.ocr = text, True


def process_document(
    doc: DocumentRow, store: Store, embedder: Embedder, topic_fn: TopicFn, ocr_fn: OcrFn | None = None
) -> None:
    try:
        store.set_status(doc.id, "okunuyor")
        data = store.download(doc.storage_path)
        pages = extract_pages(data, doc.file_name)
        _run_ocr(doc, store, data, pages, ocr_fn or ocr_pages)
        if all(len(p.text) < 20 for p in pages):
            raise UnsupportedFile(
                "Bu dosyadan okunabilir metin çıkarılamadı. Sayfalar boş, çok bulanık ya da yalnızca resimden oluşuyor olabilir."
            )
        store.set_status(doc.id, "konular", page_count=len(pages))

        topics = topic_fn(pages, doc.file_name)
        topic_ids = store.insert_topics(doc, [t.title for t in topics], store.next_topic_position(doc.course_id))
        by_page = page_topic_map(topics)

        chunks = chunk_pages(pages)
        # E5/mpnet modelleri kısa metinlerde de iyi çalışır; toplu gönderim hızlıdır.
        vectors = embedder.embed([c.content for c in chunks])
        rows = []
        ocr_numbers = {p.number for p in pages if p.ocr}
        for chunk, vec in zip(chunks, vectors, strict=True):
            idx = by_page.get(chunk.page)
            rows.append(
                {
                    "document_id": doc.id,
                    "course_id": doc.course_id,
                    "user_id": doc.user_id,
                    "topic_id": topic_ids[idx] if idx is not None else None,
                    "page": chunk.page,
                    "content": chunk.content,
                    "ocr": chunk.page in ocr_numbers,
                    "embedding": vec,
                }
            )
        for i in range(0, len(rows), 200):
            store.insert_chunks(rows[i : i + 200])
        store.set_status(doc.id, "hazir")
    except (UnsupportedFile, LLMError, OcrUnavailable) as e:
        store.set_status(doc.id, "hata", error=str(e))
    except Exception:
        log.exception("Dosya işlenemedi: %s", doc.id)
        store.set_status(doc.id, "hata", error="Dosya işlenirken bir hata oluştu. Lütfen tekrar deneyin.")
