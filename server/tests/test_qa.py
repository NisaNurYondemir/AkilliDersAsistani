from app import main
from app.qa import AnswerPart, Citation, LLMAnswer, to_answer
from app.retrieval import Hit

from .fixtures import make_pdf
from .test_api import register

H = [
    Hit("c1", "d1", "Hafta3.pdf", 4, "A* algoritması f = g + h değerini kullanır.", None),
    Hit("c2", "d1", "Hafta3.pdf", 5, "Sezgisel fonksiyon kabul edilebilir olmalıdır.", None),
]


def test_to_answer_maps_citations_to_pages():
    llm = LLMAnswer(parts=[
        AnswerPart(origin="kaynak", text="A* f = g + h kullanır.", citations=[Citation(excerpt=1, quote="f = g + h"), Citation(excerpt=9, quote="x")]),
        AnswerPart(origin="kaynak", text="h kabul edilebilir olmalı.", citations=[Citation(excerpt=2, quote="kabul edilebilir")]),
    ])
    a = to_answer(llm, H)
    assert [(s.page, s.quote) for s in a.parts[0].sources] == [(4, "f = g + h")]  # geçersiz 9 atıldı
    assert a.parts[1].sources[0].page == 5


def test_part_without_valid_source_is_general_knowledge():
    a = to_answer(LLMAnswer(parts=[
        AnswerPart(origin="kaynak", text="Uydurma kaynak.", citations=[Citation(excerpt=9, quote="x")]),
        AnswerPart(origin="genel", text="Genel bilgi.", citations=[Citation(excerpt=1, quote="x")]),
    ]), H)
    assert [(p.origin, p.sources) for p in a.parts] == [("genel", []), ("genel", [])]


def test_wrong_excerpt_number_is_corrected_by_quote():
    part = AnswerPart(origin="kaynak", text="x", citations=[Citation(excerpt=1, quote="kabul  edilebilir olmalıdır")])
    assert to_answer(LLMAnswer(parts=[part]), H).parts[0].sources[0].page == 5


def _setup_course(client, monkeypatch):
    """Gerçek veritabanında, sahte embedding ve sahte modelle bir dersi doldurur."""
    from app.topics import Topic

    class KeywordEmbedder:
        # 'arama' geçen metinler bir yöne, diğerleri başka yöne düşer.
        def embed(self, texts):
            return [([1.0, 0.0] if "arama" in t.lower() or "a*" in t.lower() else [0.0, 1.0]) + [0.0] * 766 for t in texts]

    monkeypatch.setattr(main, "get_embedder", lambda: KeywordEmbedder())
    monkeypatch.setattr(main, "extract_topics", lambda pages, name: [Topic(title="Arama", pages=[1, 2])])
    h = register(client)
    course = client.post("/courses", json={"name": "Yapay Zeka"}, headers=h).json()
    pdf = make_pdf(["Hava durumu bu dersin konusu değildir, sadece bir örnek sayfadır.", "A* arama algoritması f = g + h değerini en küçük olan düğümü seçer."])
    client.post(f"/courses/{course['id']}/documents", files={"file": ("Hafta3.pdf", pdf, "application/pdf")}, headers=h)
    return h, course


def test_ask_returns_sourced_answer(client, monkeypatch):
    from app import qa

    h, course = _setup_course(client, monkeypatch)
    seen = {}

    def fake_parse(prompt, schema, **kw):
        seen["prompt"] = prompt
        return LLMAnswer(parts=[AnswerPart(origin="kaynak", text="A* f = g + h en küçük düğümü seçer.", citations=[Citation(excerpt=1, quote="f = g + h")])])

    monkeypatch.setattr(qa, "parse", fake_parse)
    r = client.post(f"/courses/{course['id']}/ask", json={"question": "A* arama nasıl çalışır?"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["parts"][0]["origin"] == "kaynak"
    src = body["parts"][0]["sources"][0]
    assert (src["file_name"], src["page"]) == ("Hafta3.pdf", 2)
    assert "[1] (Hafta3.pdf, sayfa 2)" in seen["prompt"]

    page = client.get(f"/documents/{src['document_id']}/pages/2", params={"quote": "f = g + h"}, headers=h).json()
    assert page["page_count"] == 2 and page["highlighted"] is True
    assert page["image"].startswith("data:image/png;base64,")


def test_ask_outside_sources_and_follow_up(client, monkeypatch):
    from app import qa

    h, course = _setup_course(client, monkeypatch)
    seen = {}

    def fake_parse(prompt, schema, **kw):
        seen["prompt"] = prompt
        return LLMAnswer(parts=[AnswerPart(origin="genel", text="Fotosentez ışıkla besin üretimidir.")])

    monkeypatch.setattr(qa, "parse", fake_parse)
    body = {"question": "Peki fotosentez nedir?", "history": [{"question": "A* nedir?", "answer": "Bir arama algoritmasıdır."}]}
    r = client.post(f"/courses/{course['id']}/ask", json=body, headers=h).json()
    assert r["parts"][0]["origin"] == "genel" and r["parts"][0]["sources"] == []
    assert "Öğrenci: A* nedir?" in seen["prompt"]


def test_search_falls_back_to_words_without_vectors(client, monkeypatch):
    from app import qa

    h, course = _setup_course(client, monkeypatch)

    class NoQuota:
        def embed(self, texts):
            return [None] * len(texts)

    monkeypatch.setattr(main, "get_embedder", lambda: NoQuota())
    client.post(f"/courses/{course['id']}/documents", files={"file": ("y.pdf", make_pdf(["Karar ağaçları entropi hesaplayarak veriyi dallara böler ve sınıflandırır."]), "application/pdf")}, headers=h)
    seen = {}
    monkeypatch.setattr(qa, "parse", lambda prompt, schema, **kw: seen.update(p=prompt) or LLMAnswer(parts=[]))
    client.post(f"/courses/{course['id']}/ask", json={"question": "karar ağacı veriyi nasıl böler"}, headers=h)
    assert "[1] (y.pdf, sayfa 1)" in seen["p"]


def test_page_viewer_is_private_and_bounded(client, monkeypatch):
    h, course = _setup_course(client, monkeypatch)
    doc_id = client.get(f"/courses/{course['id']}", headers=h).json()["documents"][0]["id"]
    other = register(client, "baska@ornek.com")
    assert client.get(f"/documents/{doc_id}/pages/1", headers=other).status_code == 404
    assert client.get(f"/documents/{doc_id}/pages/99", headers=h).status_code == 404


def test_ask_quota_error_is_503(client, monkeypatch):
    from app import qa
    from app.llm import LLMError

    h, course = _setup_course(client, monkeypatch)

    def quota(*a, **k):
        raise LLMError("Gemini ücretsiz kullanım sınırı doldu.")

    monkeypatch.setattr(qa, "parse", quota)
    r = client.post(f"/courses/{course['id']}/ask", json={"question": "A* arama nedir?"}, headers=h)
    assert r.status_code == 503 and "sınırı" in r.json()["detail"]
