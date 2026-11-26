"""Claude API çağrıları. Model ve düşünme seviyesi ayarlardan gelir."""

from functools import lru_cache
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from .config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


@lru_cache
def get_client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key or None
    return anthropic.Anthropic(api_key=key)


def parse(prompt: str, schema: type[T], *, system: str, effort: str = "medium") -> T:
    """Claude'dan şemaya uyan, doğrulanmış bir yanıt alır."""
    settings = get_settings()
    response = get_client().beta.messages.parse(
        model=settings.claude_model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
        output_config={"effort": effort},
        # Güvenlik filtresi isteği reddederse sunucu tarafında uygun bir modelle yeniden dener.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise LLMError("Model isteği yanıtlamadı.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise LLMError("Model yanıtı eksik kaldı.")
    return response.parsed_output
