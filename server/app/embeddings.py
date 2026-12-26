"""Metin parçalarını vektöre çevirir (768 boyut).

gemini (varsayılan): Gemini'nin ücretsiz vektör modeli; bellek ve indirme gerektirmez.
yerel: bilgisayarda çalışan çok dilli model; ilk kullanımda ~1 GB indirir, kota harcamaz.
"""

import logging
import math
from functools import lru_cache
from typing import Protocol

from .config import get_settings
from .llm import gemini_client

log = logging.getLogger(__name__)
DIM = 768
Vector = list[float]


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[Vector | None]: ...


def model_name() -> str:
    return "paraphrase-multilingual-mpnet-base-v2" if get_settings().embeddings == "yerel" else "gemini-embedding-001"


class GeminiEmbedder:
    BATCH = 50

    def embed(self, texts: list[str]) -> list[Vector | None]:
        """Kota dolarsa kalan metinler için None döner; o parçalar kelime aramasıyla bulunur."""
        from google.genai import types

        out: list[Vector | None] = []
        config = types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY", output_dimensionality=DIM)
        for i in range(0, len(texts), self.BATCH):
            try:
                r = gemini_client().models.embed_content(model=model_name(), contents=texts[i : i + self.BATCH], config=config)
            except Exception as e:  # vektör olmadan da çalışılabilir; dosya işleme bu yüzden durmasın
                log.warning("Vektör üretilemedi, kelime araması kullanılacak: %s", e)
                break
            out += [_normalize(e.values) for e in r.embeddings]
        return out + [None] * (len(texts) - len(out))


def _normalize(v: Vector) -> Vector:
    size = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / size for x in v]


class LocalEmbedder:
    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding("sentence-transformers/paraphrase-multilingual-mpnet-base-v2")

    def embed(self, texts: list[str]) -> list[Vector | None]:
        return [vec.tolist() for vec in self._model.embed(texts)]


@lru_cache
def get_embedder() -> Embedder:
    return LocalEmbedder() if get_settings().embeddings == "yerel" else GeminiEmbedder()
