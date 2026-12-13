from app.chunking import chunk_pages
from app.extract import Page, extract_pages, needs_ocr
from app.ingest import DocumentRow, process_document
from app.topics import Topic, page_topic_map

from .fixtures import make_pdf, make_pptx


def test_pdf_pages_keep_numbers_and_turkish_text():
    pdf = make_pdf(["Fotosentez ışık enerjisini kullanır.", "", "Hücre zarı seçici geçirgendir."])
    pages = extract_pages(pdf, "Biyoloji.PDF")
    assert [p.number for p in pages] == [1, 2, 3]
    assert "ışık" in pages[0].text
    assert "Hücre" in pages[2].text
    assert needs_ocr(pages) == [2]


def test_pptx_slides_become_pages():
    pptx = make_pptx(["Türev\nAnlık değişim hızı", "İntegral\nAlan hesabı"])
    pages = extract_pages(pptx, "matematik.pptx")
    assert [p.number for p in pages] == [1, 2]
    assert "Türev" in pages[0].text and "değişim" in pages[0].text


def test_unsupported_file():
    import pytest
    from app.extract import UnsupportedFile

    with pytest.raises(UnsupportedFile):
        extract_pages(b"x", "notlar.docx")


def test_chunking_splits_long_pages_and_keeps_page():
    long = ("Bu bir cümle. " * 300).strip()
    chunks = chunk_pages([Page(1, "kısa"), Page(2, long), Page(3, "")])
    assert chunks[0].page == 1
    assert all(c.page == 2 for c in chunks[1:])
    assert len(chunks) > 3
    assert all(len(c.content) <= 1200 for c in chunks)


def test_page_topic_map():
    m = page_topic_map([Topic(title="A", pages=[1, 2]), Topic(title="B", pages=[2, 3])])
    assert m == {1: 0, 2: 0, 3: 1}


class FakeStore:
    def __init__(self, data: bytes):
        self.data = data
        self.statuses: list[tuple] = []
        self.topics: list[str] = []
        self.chunks: list[dict] = []

    def download(self, path):
        return self.data

    def set_status(self, doc_id, status, error=None, page_count=None, note=None):
        self.statuses.append((status, error, page_count))
        self.notes = getattr(self, "notes", []) + [note]

    def next_topic_position(self, course_id):
        return 3

    def insert_topics(self, doc, titles, start_position):
        self.topics += titles
        return [f"t{start_position + i}" for i in range(len(titles))]

    def insert_chunks(self, rows):
        self.chunks += rows


class FakeEmbedder:
    def embed(self, texts):
        return [[float(len(t))] * 768 for t in texts]


DOC = DocumentRow(id="d1", course_id="c1", user_id="u1", file_name="ders.pdf", storage_path="u1/c1/ders.pdf")


def test_process_document_happy_path():
    store = FakeStore(make_pdf(["Fotosentez nedir ve nerede olur?", "Solunum nedir ve neden gerekir?"]))
    topics = lambda pages, name: [Topic(title="Fotosentez", pages=[1]), Topic(title="Solunum", pages=[2])]
    process_document(DOC, store, FakeEmbedder(), topics)
    assert [s[0] for s in store.statuses] == ["okunuyor", "konular", "hazir"]
    assert store.statuses[1][2] == 2
    assert store.topics == ["Fotosentez", "Solunum"]
    assert [(c["page"], c["topic_id"]) for c in store.chunks] == [(1, "t3"), (2, "t4")]
    assert all(len(c["embedding"]) == 768 for c in store.chunks)


def test_process_document_unreadable_pdf_gets_clear_error():
    store = FakeStore(make_pdf(["", ""]))
    process_document(DOC, store, FakeEmbedder(), lambda p, n: [], ocr_fn=lambda data, nums, progress: {})
    status, error, _ = store.statuses[-1]
    assert status == "hata" and "okunabilir metin" in error


def test_process_document_unexpected_error_is_reported():
    store = FakeStore(make_pdf(["Burada okunabilir bir metin var."]))

    def boom(pages, name):
        raise RuntimeError("API kapalı")

    process_document(DOC, store, FakeEmbedder(), boom)
    assert store.statuses[-1][0] == "hata"
    assert store.chunks == []


def test_llm_error_message_reaches_user():
    from app.llm import LLMError

    store = FakeStore(make_pdf(["Burada okunabilir bir metin var."]))

    def quota(pages, name):
        raise LLMError("Gemini ücretsiz kullanım sınırı doldu.")

    process_document(DOC, store, FakeEmbedder(), quota)
    assert store.statuses[-1][:2] == ("hata", "Gemini ücretsiz kullanım sınırı doldu.")
