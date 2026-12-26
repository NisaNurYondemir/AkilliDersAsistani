"""Kaynak görüntüleyici için tek bir sayfayı (PDF ise görüntü olarak, alıntı vurgulu) hazırlar."""

import base64
from dataclasses import dataclass

from .extract import extract_pages
from .ocr import engine, ocr_textpage


@dataclass
class PageView:
    page: int
    page_count: int
    text: str
    image: str | None  # data:image/png;base64,...
    highlighted: bool
    ocr: bool = False  # Taranmış sayfa; metin OCR ile okundu


def _variants(quote: str) -> list[str]:
    q = " ".join(quote.split())
    words = q.split()
    out = [q]
    if len(words) > 6:
        out += [" ".join(words[:6]), " ".join(words[-6:])]
    return [v for v in out if len(v) >= 4]


def render_page(
    data: bytes, file_name: str, page: int, quote: str | None = None, zoom: float = 1.6, ocr: bool = False
) -> PageView:
    if file_name.lower().endswith(".pdf"):
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if not 1 <= page <= doc.page_count:
                raise IndexError("Sayfa bulunamadı.")
            p = doc[page - 1]
            # Taranmış sayfada metin katmanı yok; Tesseract açıksa alıntının yeri OCR katmanından bulunur.
            tp = ocr_textpage(p) if ocr and engine() == "tesseract" else None
            text = p.get_text("text", textpage=tp) if tp else p.get_text("text")
            highlighted = False
            if quote:
                for v in _variants(quote):
                    rects = p.search_for(v, textpage=tp) if tp else p.search_for(v)
                    if rects:
                        for r in rects:
                            p.add_highlight_annot(r)
                        highlighted = True
                        break
            png = p.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True).tobytes("png")
            return PageView(page, doc.page_count, text, "data:image/png;base64," + base64.b64encode(png).decode(), highlighted, ocr)

    pages = extract_pages(data, file_name)
    if not 1 <= page <= len(pages):
        raise IndexError("Sayfa bulunamadı.")
    text = pages[page - 1].text
    highlighted = bool(quote) and any(v.lower() in " ".join(text.split()).lower() for v in _variants(quote or ""))
    return PageView(page, len(pages), text, None, highlighted)
