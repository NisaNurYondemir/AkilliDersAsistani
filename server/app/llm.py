"""Google Gemini çağrıları.

Ücretsiz katmanda her modelin dakika ve gün kotası ayrıdır. Bir modelin kotası dolduğunda ya da model
yanıt vermediğinde sıradaki modele geçilir; böylece kullanılabilir toplam istek sayısı artar.
"""

import logging
import threading
import time
from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel

from .config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

MINUTE_WAIT = 60       # dakika kotası dolan model bu kadar saniye atlanır
SLOW_WAIT = 10 * 60    # süresi içinde yanıt vermeyen model; sonraki istekler aynı beklemeyi yaşamasın
DAY_WAIT = 60 * 60     # gün kotası dolan ya da bulunamayan model bir saat atlanır
REQUEST_TIMEOUT = 120  # bu sürede yanıt vermeyen model bırakılır (kütüphanenin kendi süre sınırı yoktur)
TOTAL_TIMEOUT = 240    # bütün modeller için toplam süre


class LLMError(RuntimeError):
    """Kullanıcıya gösterilebilecek, Türkçe açıklamalı model hatası."""


_lock = threading.Lock()
_blocked: dict[str, float] = {}  # model -> yeniden denenebileceği zaman


def _block(model: str, seconds: float) -> None:
    with _lock:
        _blocked[model] = time.monotonic() + seconds


def model_order(effort: str) -> list[str]:
    """Zor işlerde (soru, özet) güçlü modeller, basit işlerde (OCR, konu başlığı) kotası bol 'lite' modeller önce gelir."""
    models = [m.strip() for m in get_settings().gemini_models.split(",") if m.strip()]
    if effort == "low":
        models.sort(key=lambda m: "lite" not in m)
    with _lock:
        now = time.monotonic()
        return [m for m in models if _blocked.get(m, 0) <= now]


@lru_cache
def gemini_client():
    from google import genai
    from google.genai import types

    key = get_settings().gemini_api_key
    if not key:
        raise LLMError("GEMINI_API_KEY ayarlı değil. server/.env dosyasına Gemini anahtarını yazın.")
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT * 1000))


def parse(prompt: str, schema: type[T], *, system: str, effort: str = "medium", images: list[bytes] | None = None) -> T:
    """Modelden şemaya uyan, doğrulanmış bir yanıt alır. images: isteğe bağlı PNG sayfa görüntüleri."""
    import httpx
    from google.genai import errors, types

    client = gemini_client()
    contents: str | list = prompt
    if images:
        contents = [types.Part.from_bytes(data=img, mime_type="image/png") for img in images] + [prompt]
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0.2 if effort == "low" else 0.7,
    )
    problem = "Gemini ücretsiz kullanım sınırı doldu. Bir dakika bekleyip tekrar deneyin; sürerse günlük kota dolmuştur ve ertesi gün yenilenir."
    deadline = time.monotonic() + TOTAL_TIMEOUT
    for model in model_order(effort):
        if time.monotonic() > deadline:
            break
        try:
            response = client.models.generate_content(model=model, contents=contents, config=config)
        except errors.ClientError as e:
            if e.code == 429:
                _block(model, DAY_WAIT if "PerDay" in str(e) else MINUTE_WAIT)
            elif e.code == 404:
                _block(model, DAY_WAIT)
                problem = "Ayarlı Gemini modelleri bulunamadı. GEMINI_MODELS değerini kontrol edin."
            elif e.code in (401, 403) or "API key" in str(e):
                raise LLMError("Gemini anahtarı geçersiz ya da yetkisiz. GEMINI_API_KEY değerini kontrol edin.") from e
            else:
                raise LLMError(f"Gemini isteği başarısız oldu ({e.code}).") from e
            log.warning("%s atlandı (%s), sıradaki model denenecek", model, e.code)
            continue
        except (errors.ServerError, httpx.TransportError) as e:
            log.warning("%s yanıt vermedi (%s), sıradaki model denenecek", model, type(e).__name__)
            _block(model, SLOW_WAIT if isinstance(e, httpx.TimeoutException) else 20)
            problem = "Gemini şu an yanıt vermiyor. Biraz sonra tekrar deneyin."
            continue
        if isinstance(response.parsed, schema):
            return response.parsed
        try:
            return schema.model_validate_json(response.text or "")
        except ValueError:
            problem = "Model geçerli bir yanıt üretmedi. Tekrar deneyin."
    raise LLMError(problem)
