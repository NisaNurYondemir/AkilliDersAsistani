import pytest

from app import ocr
from app.config import get_settings
from app.extract import extract_pages, needs_ocr
from app.ingest import process_document
from app.ocr import OcrPage, OcrResult, OcrUnavailable

from .fixtures import make_pdf, make_scanned_pdf
from .test_ingest import DOC, FakeEmbedder, FakeStore
from .test_api import register

TEXT = "Sezgisel arama yöntemleri: A* algoritması f = g + h değerini en küçük olan düğümü seçer. Öğrenciler bu konuyu çalışır."


def test_scanned_pages_are_detected():
    pdf = make_scanned_pdf([TEXT, ""])
    pages = extract_pages(pdf, "tarama.pdf")
    assert pages[0].text == "" and pages[0].scanned
    assert needs_ocr(pages) == [1, 2]
    assert needs_ocr(extract_pages(make_pdf([TEXT]), "normal.pdf")) == []


def test_bundled_turkish_ocr_reads_scanned_page():
    assert ocr.tessdata_dir() is not None  # server/tessdata/tur.traineddata projeyle gelir
    got = ocr.ocr_tesseract(make_scanned_pdf([TEXT]), [1])[1]
    assert "algoritması" in got and "düğümü" in got and "Öğrenciler" in got


def test_engine_choice(monkeypatch):
    monkeypatch.setenv("OCR_ENGINE", "gemini")
    get_settings.cache_clear()
    assert ocr.engine() == "gemini"
    monkeypatch.setenv("OCR_ENGINE", "auto")
    get_settings.cache_clear()
    assert ocr.engine() == "tesseract"
    monkeypatch.setenv("TESSDATA_DIR", "/yok")
    monkeypatch.setattr(ocr, "BUNDLED_TESSDATA", ocr.Path("/yok"))
    monkeypatch.setattr(ocr, "SYSTEM_TESSDATA", [])
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
    get_settings.cache_clear()
    assert ocr.engine() == "gemini"
    get_settings.cache_clear()


def test_gemini_ocr_batches_pages(monkeypatch):
    calls = []

    def fake_parse(prompt, schema, *, system, effort, images):
        calls.append(len(images))
        return OcrResult(pages=[OcrPage(image=i + 1, text=f"metin {len(calls)}-{i}") for i in range(len(images))] + [OcrPage(image=99, text="x")])

    monkeypatch.setattr(ocr, "parse", fake_parse)
    monkeypatch.setattr(ocr, "GEMINI_PAUSE", 0)
    progress = []
    out = ocr.ocr_gemini(make_scanned_pdf(["a"] * 10, dpi=50), list(range(1, 11)), lambda d, t: progress.append(d))
    assert calls == [8, 2] and progress == [8, 10]
    assert out[9] == "metin 2-0" and len(out) == 10


def test_ingest_runs_ocr_and_marks_chunks():
    store = FakeStore(make_scanned_pdf([TEXT, "x"]))
    seen = {}

    def fake_ocr(data, numbers, progress):
        seen["numbers"] = numbers
        progress(len(numbers), len(numbers))
        return {1: TEXT}

    process_document(DOC, store, FakeEmbedder(), lambda p, n: [], ocr_fn=fake_ocr)
    assert seen["numbers"] == [1, 2]
    assert store.statuses[-1][0] == "hazir"
    assert any(n and "Taranmış sayfalar okunuyor: 2/2" in n for n in store.notes)
    assert [c["ocr"] for c in store.chunks] == [True]


def test_ocr_unavailable_is_reported():
    store = FakeStore(make_scanned_pdf([TEXT]))

    def no_ocr(data, numbers, progress):
        raise OcrUnavailable("OCR kapalı.")

    process_document(DOC, store, FakeEmbedder(), lambda p, n: [], ocr_fn=no_ocr)
    assert store.statuses[-1][:2] == ("hata", "OCR kapalı.")


def test_scanned_upload_end_to_end_with_highlight(client, monkeypatch):
    """Gerçek OCR ile: taranmış PDF yüklenir, soru cevabındaki alıntı taranmış sayfada vurgulanır."""
    from app import main
    from app.topics import Topic

    class E:
        def embed(self, texts):
            return [[1.0] + [0.0] * 767 for _ in texts]

    monkeypatch.setattr(main, "get_embedder", lambda: E())
    monkeypatch.setattr(main, "extract_topics", lambda pages, name: [Topic(title="Arama", pages=[1])])
    h = register(client)
    course = client.post("/courses", json={"name": "YZ"}, headers=h).json()
    client.post(f"/courses/{course['id']}/documents", files={"file": ("tarama.pdf", make_scanned_pdf([TEXT]), "application/pdf")}, headers=h)
    doc = client.get(f"/courses/{course['id']}", headers=h).json()["documents"][0]
    assert doc["status"] == "hazir", doc
    assert doc["note"] is None
    view = client.get(f"/documents/{doc['id']}/pages/1", params={"quote": "en küçük olan düğümü"}, headers=h).json()
    assert view["ocr"] is True and view["highlighted"] is True and "algoritması" in view["text"]
