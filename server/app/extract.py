"""Yüklenen dosyalardan sayfa numaralı metin çıkarma."""

from dataclasses import dataclass
from io import BytesIO


@dataclass
class Page:
    number: int  # 1'den başlar; PPTX'te slayt numarası
    text: str
    scanned: bool = False  # Sayfanın çoğu resim, metni az: büyük olasılıkla taranmış
    ocr: bool = False      # Metin OCR ile okundu


class UnsupportedFile(ValueError):
    pass


def extract_pages(data: bytes, file_name: str) -> list[Page]:
    name = file_name.lower()
    if name.endswith(".pdf"):
        return _pdf_pages(data)
    if name.endswith(".pptx"):
        return _pptx_pages(data)
    raise UnsupportedFile("Yalnızca PDF ve PPTX dosyaları destekleniyor.")


def _pdf_pages(data: bytes) -> list[Page]:
    import pymupdf

    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for i, page in enumerate(doc, start=1):
            text = _clean(page.get_text("text"))
            pages.append(Page(i, text, scanned=len(text) < 200 and _image_coverage(page) > 0.5))
    return pages


def _image_coverage(page) -> float:
    """Sayfanın ne kadarının resimle kaplı olduğu (0-1)."""
    area = abs(page.rect)
    if not area:
        return 0.0
    covered = 0.0
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        covered += max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return min(1.0, covered / area)


def _pptx_pages(data: bytes) -> list[Page]:
    from pptx import Presentation

    prs = Presentation(BytesIO(data))
    pages = []
    for i, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
        pages.append(Page(i, _clean("\n".join(parts))))
    return pages


def _clean(text: str) -> str:
    lines = [line.strip() for line in text.replace("\x00", "").splitlines()]
    return "\n".join(line for line in lines if line)


def needs_ocr(pages: list[Page], min_chars_per_page: int = 20) -> list[int]:
    """Okunabilir metni olmayan ya da taranmış görünen sayfaların numaraları."""
    return [p.number for p in pages if len(p.text) < min_chars_per_page or p.scanned]
