"""Yükleme hattı: dosyayı indir, metni çıkar, parçala, vektöre çevir, konuları bul, kaydet."""

import logging
from dataclasses import dataclass
from typing import Callable, Protocol

from .chunking import chunk_pages
from .embeddings import Embedder
from .extract import Page, UnsupportedFile, extract_pages, needs_ocr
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
    def set_status(self, doc_id: str, status: str, error: str | None = None, page_count: int | None = None) -> None: ...
    def next_topic_position(self, course_id: str) -> int: ...
    def insert_topics(self, doc: DocumentRow, titles: list[str], start_position: int) -> list[str]: ...
    def insert_chunks(self, rows: list[dict]) -> None: ...


TopicFn = Callable[[list[Page], str], list[Topic]]


def process_document(doc: DocumentRow, store: Store, embedder: Embedder, topic_fn: TopicFn) -> None:
    try:
        store.set_status(doc.id, "okunuyor")
        pages = extract_pages(store.download(doc.storage_path), doc.file_name)
        empty = needs_ocr(pages)
        if len(empty) == len(pages):
            raise UnsupportedFile(
                "Bu dosyada okunabilir metin yok (taranmış olabilir). Taranmış PDF desteği ekleniyor."
            )
        store.set_status(doc.id, "konular", page_count=len(pages))

        topics = topic_fn(pages, doc.file_name)
        topic_ids = store.insert_topics(doc, [t.title for t in topics], store.next_topic_position(doc.course_id))
        by_page = page_topic_map(topics)

        chunks = chunk_pages(pages)
        # E5/mpnet modelleri kısa metinlerde de iyi çalışır; toplu gönderim hızlıdır.
        vectors = embedder.embed([c.content for c in chunks])
        rows = []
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
                    "embedding": vec,
                }
            )
        for i in range(0, len(rows), 200):
            store.insert_chunks(rows[i : i + 200])
        store.set_status(doc.id, "hazir")
    except UnsupportedFile as e:
        store.set_status(doc.id, "hata", error=str(e))
    except Exception:
        log.exception("Dosya işlenemedi: %s", doc.id)
        store.set_status(doc.id, "hata", error="Dosya işlenirken bir hata oluştu. Lütfen tekrar deneyin.")
