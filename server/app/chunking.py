"""Sayfa metinlerini arama için parçalara böler. Her parça tek bir sayfaya aittir."""

from dataclasses import dataclass

from .extract import Page


@dataclass
class Chunk:
    page: int
    content: str


def chunk_pages(pages: list[Page], max_chars: int = 1200, overlap: int = 200) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        text = page.text
        if not text:
            continue
        if len(text) <= max_chars:
            chunks.append(Chunk(page.number, text))
            continue
        start = 0
        while start < len(text):
            end = min(start + max_chars, len(text))
            if end < len(text):
                # Mümkünse paragraf ya da cümle sonunda kes.
                cut = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
                if cut > start + max_chars // 2:
                    end = cut + 1
            chunks.append(Chunk(page.number, text[start:end].strip()))
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks
