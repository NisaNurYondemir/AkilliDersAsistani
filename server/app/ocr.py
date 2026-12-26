"""Taranmış PDF sayfalarını okuma (OCR).

İki yol var:
- tesseract (varsayılan): PyMuPDF'in içindeki Tesseract motoru, server/tessdata/tur.traineddata
  Türkçe dil dosyasıyla çalışır. Ayrı bir program kurmak gerekmez, ücretsiz ve sınırsızdır.
- gemini: sayfa görüntüleri Gemini'ye gönderilir. El yazısı ve bozuk taramalarda daha iyi okuyabilir
  ama ücretsiz katmanın dakika ve gün sınırları vardır.

OCR_ENGINE=auto iken dil dosyası bulunursa tesseract, bulunamazsa gemini kullanılır.
"""

import logging
import os
import time
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from .config import get_settings
from .llm import LLMError, parse

log = logging.getLogger(__name__)

BUNDLED_TESSDATA = Path(__file__).resolve().parents[1] / "tessdata"
SYSTEM_TESSDATA = [
    r"C:\Program Files\Tesseract-OCR\tessdata",
    "/usr/share/tesseract-ocr/5/tessdata",
    "/usr/share/tesseract-ocr/4.00/tessdata",
    "/opt/homebrew/share/tessdata",
    "/usr/local/share/tessdata",
]
OCR_DPI = 300
GEMINI_DPI = 150
GEMINI_PAGES_PER_CALL = 8  # az istek harcamak için
GEMINI_PAUSE = 6.5  # saniye; ücretsiz katman dakikada ~10 istek kabul eder


class OcrUnavailable(RuntimeError):
    pass


def tessdata_dir() -> str | None:
    """Türkçe dil dosyasının (tur.traineddata) bulunduğu klasör."""
    candidates = [get_settings().tessdata_dir, str(BUNDLED_TESSDATA), os.environ.get("TESSDATA_PREFIX"), *SYSTEM_TESSDATA]
    for c in candidates:
        if c and (Path(c) / "tur.traineddata").is_file():
            return str(Path(c))
    return None


def engine() -> str:
    """Kullanılacak OCR yolu: 'tesseract', 'gemini' ya da 'kapali'."""
    choice = get_settings().ocr_engine.lower()
    if choice in ("tesseract", "gemini", "kapali"):
        return choice
    return "tesseract" if tessdata_dir() else "gemini"


def _clean(text: str) -> str:
    lines = [line.strip() for line in text.replace("\x00", "").splitlines()]
    return "\n".join(line for line in lines if line)


Progress = Callable[[int, int], None]


def ocr_tesseract(data: bytes, numbers: list[int], progress: Progress | None = None) -> dict[int, str]:
    import pymupdf

    td = tessdata_dir()
    if td is None:
        raise OcrUnavailable("Türkçe OCR dil dosyası (server/tessdata/tur.traineddata) bulunamadı.")
    out = {}
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for i, n in enumerate(numbers, start=1):
            page = doc[n - 1]
            try:
                tp = page.get_textpage_ocr(language="tur", dpi=OCR_DPI, full=True, tessdata=td)
            except RuntimeError as e:
                raise OcrUnavailable(f"OCR motoru çalışmadı: {e}") from e
            out[n] = _clean(page.get_text("text", textpage=tp))
            if progress:
                progress(i, len(numbers))
    return out


SYSTEM = (
    "Sen bir OCR sistemisin. Sana taranmış ders sayfalarının görüntüleri verilir. Her sayfadaki "
    "metni olduğu gibi, Türkçe karakterleri (ç, ğ, ı, İ, ö, ş, ü) doğru yazarak çıkar. Yorum ekleme, "
    "özetleme, düzeltme yapma. Başlıkları ve maddeleri ayrı satırlara yaz. Formülleri düz metinle yaz "
    "(ör. f = g + h). Okunamayan sayfa için boş metin ver."
)


class OcrPage(BaseModel):
    image: int = Field(description="Görüntünün sırası, 1'den başlar")
    text: str


class OcrResult(BaseModel):
    pages: list[OcrPage]


def _render(data: bytes, numbers: list[int], dpi: int) -> dict[int, bytes]:
    import pymupdf

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return {n: doc[n - 1].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY).tobytes("png") for n in numbers}


def ocr_gemini(data: bytes, numbers: list[int], progress: Progress | None = None) -> dict[int, str]:
    out: dict[int, str] = {}
    for start in range(0, len(numbers), GEMINI_PAGES_PER_CALL):
        if start:
            time.sleep(GEMINI_PAUSE)
        batch = numbers[start : start + GEMINI_PAGES_PER_CALL]
        images = _render(data, batch, GEMINI_DPI)
        result = parse(
            f"{len(batch)} sayfa görüntüsü var. Her görüntünün metnini sırasıyla ver.",
            OcrResult,
            system=SYSTEM,
            effort="low",
            images=[images[n] for n in batch],
        )
        for p in result.pages:
            if 1 <= p.image <= len(batch):
                out[batch[p.image - 1]] = _clean(p.text)
        if progress:
            progress(start + len(batch), len(numbers))
    return out


def ocr_pages(data: bytes, numbers: list[int], progress: Progress | None = None) -> dict[int, str]:
    """Verilen PDF sayfalarını okur; sayfa numarası -> metin."""
    if not numbers:
        return {}
    which = engine()
    if which == "kapali":
        raise OcrUnavailable("OCR kapalı (OCR_ENGINE=kapali), taranmış sayfalar okunamadı.")
    if which == "tesseract":
        return ocr_tesseract(data, numbers, progress)
    try:
        return ocr_gemini(data, numbers, progress)
    except LLMError as e:
        raise OcrUnavailable(f"Taranmış sayfalar Gemini ile okunamadı: {e}") from e


def ocr_textpage(page):
    """Kaynak görüntüleyicide taranmış sayfada alıntıyı vurgulamak için OCR metin katmanı (yoksa None)."""
    td = tessdata_dir()
    if td is None:
        return None
    try:
        return page.get_textpage_ocr(language="tur", dpi=200, full=True, tessdata=td)
    except RuntimeError:
        return None
