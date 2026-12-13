from io import BytesIO


def make_pdf(pages: list[str]) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            # Türkçe karakterler için gömülü bir Unicode yazı tipi kullanılır.
            page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 760), f"<p>{text}</p>")
    data = doc.tobytes()
    doc.close()
    return data


def make_pptx(slides: list[str]) -> bytes:
    from pptx import Presentation

    prs = Presentation()
    for text in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = text.split("\n")[0]
        slide.placeholders[1].text = "\n".join(text.split("\n")[1:])
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_scanned_pdf(pages: list[str], dpi: int = 200) -> bytes:
    """Taranmış PDF benzeri: her sayfa yalnızca bir resimden oluşur, metin katmanı yoktur."""
    import pymupdf

    src = pymupdf.open(stream=make_pdf(pages), filetype="pdf")
    doc = pymupdf.open()
    for p in src:
        png = p.get_pixmap(dpi=dpi).tobytes("png")
        new = doc.new_page(width=p.rect.width, height=p.rect.height)
        new.insert_image(new.rect, stream=png)
    data = doc.tobytes()
    doc.close()
    src.close()
    return data
