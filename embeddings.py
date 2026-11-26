"""Metin parçalarını vektöre çevirir (çok dilli, Türkçe destekli, 768 boyut)."""

from functools import lru_cache
from typing import Protocol

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
DIM = 768


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    def __init__(self) -> None:
        from fastembed import TextEmbedding

        # İlk çalıştırmada model (~1 GB) indirilir ve önbelleğe alınır.
        self._model = TextEmbedding(MODEL_NAME)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [vec.tolist() for vec in self._model.embed(texts)]


@lru_cache
def get_embedder() -> Embedder:
    return FastEmbedder()
