"""Dil modeli çağrıları.

Varsayılan sağlayıcı Google Gemini'nin ücretsiz katmanıdır (LLM_PROVIDER=gemini).
Ücretli Claude API'ye geçmek için .env içinde LLM_PROVIDER=claude yazılır.
"""

from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel

from .config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Kullanıcıya gösterilebilecek, Türkçe açıklamalı model hatası."""


def parse(prompt: str, schema: type[T], *, system: str, effort: str = "medium", images: list[bytes] | None = None) -> T:
    """Modelden şemaya uyan, doğrulanmış bir yanıt alır. images: isteğe bağlı PNG sayfa görüntüleri."""
    provider = get_settings().llm_provider.lower()
    if provider == "gemini":
        return _gemini_parse(prompt, schema, system, images or [])
    if provider == "claude":
        return _claude_parse(prompt, schema, system, effort, images or [])
    raise LLMError(f"Bilinmeyen LLM_PROVIDER: {provider} (gemini veya claude olmalı)")


# --- Google Gemini (ücretsiz katman) ------------------------------------


@lru_cache
def _gemini_client():
    from google import genai

    key = get_settings().gemini_api_key
    if not key:
        raise LLMError("GEMINI_API_KEY ayarlı değil. server/.env dosyasına Gemini anahtarını yazın.")
    return genai.Client(api_key=key)


def _gemini_parse(prompt: str, schema: type[T], system: str, images: list[bytes]) -> T:
    from google.genai import errors, types

    contents: str | list = prompt
    if images:
        contents = [types.Part.from_bytes(data=img, mime_type="image/png") for img in images] + [prompt]
    try:
        response = _gemini_client().models.generate_content(
            model=get_settings().gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.3,
            ),
        )
    except errors.ClientError as e:
        if e.code == 429:
            raise LLMError("Gemini ücretsiz kullanım sınırı doldu. Bir dakika bekleyip tekrar deneyin.") from e
        if e.code in (400, 401, 403):
            raise LLMError("Gemini anahtarı geçersiz ya da yetkisiz. GEMINI_API_KEY değerini kontrol edin.") from e
        raise LLMError(f"Gemini isteği başarısız oldu ({e.code}).") from e
    except errors.ServerError as e:
        raise LLMError("Gemini şu an yanıt vermiyor. Biraz sonra tekrar deneyin.") from e

    parsed = response.parsed
    if isinstance(parsed, schema):
        return parsed
    if response.text:
        try:
            return schema.model_validate_json(response.text)
        except ValueError:
            pass
    raise LLMError("Model geçerli bir yanıt üretmedi. Tekrar deneyin.")


# --- Anthropic Claude (isteğe bağlı, ücretli) ---------------------------


@lru_cache
def _claude_client():
    import anthropic

    return anthropic.Anthropic(api_key=get_settings().anthropic_api_key or None)


def _claude_parse(prompt: str, schema: type[T], system: str, effort: str, images: list[bytes]) -> T:
    import base64

    content: str | list = prompt
    if images:
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(img).decode()}}
            for img in images
        ] + [{"type": "text", "text": prompt}]
    response = _claude_client().beta.messages.parse(
        model=get_settings().claude_model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": content}],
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
