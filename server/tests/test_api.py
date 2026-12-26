from app import main

from .fixtures import make_pdf


def register(client, email="ogrenci@ornek.com"):
    r = client.post("/auth/register", json={"email": email, "password": "gizli123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    assert client.get("/health").json() == {"durum": "çalışıyor"}


def test_register_login_and_me(client):
    h = register(client, "Nisa@Ornek.com")
    assert client.get("/me", headers=h).json()["email"] == "nisa@ornek.com"
    assert client.post("/auth/register", json={"email": "nisa@ornek.com", "password": "gizli123"}).status_code == 409
    assert client.post("/auth/login", json={"email": "nisa@ornek.com", "password": "yanlis99"}).status_code == 401
    ok = client.post("/auth/login", json={"email": "NISA@ornek.com", "password": "gizli123"})
    assert ok.status_code == 200 and ok.json()["token"]


def test_requires_login(client):
    assert client.get("/courses").status_code == 401
    assert client.get("/courses", headers={"Authorization": "Bearer bozuk"}).status_code == 401


def test_courses_are_private(client):
    a = register(client, "a@ornek.com")
    b = register(client, "b@ornek.com")
    c = client.post("/courses", json={"name": "Yapay Zeka", "exam_type": "universite"}, headers=a).json()
    assert [x["name"] for x in client.get("/courses", headers=a).json()] == ["Yapay Zeka"]
    assert client.get("/courses", headers=b).json() == []
    assert client.get(f"/courses/{c['id']}", headers=b).status_code == 404
    assert client.get("/courses/bozuk-id", headers=a).status_code == 404


def test_upload_processes_document(client, monkeypatch):
    class FakeEmbedder:
        def embed(self, texts):
            return [[0.1] * 768 for _ in texts]

    from app.topics import Topic

    monkeypatch.setattr(main, "get_embedder", lambda: FakeEmbedder())
    monkeypatch.setattr(main, "extract_topics", lambda pages, name: [Topic(title="Arama", pages=[1, 2])])

    h = register(client)
    course = client.post("/courses", json={"name": "Yapay Zeka"}, headers=h).json()
    pdf = make_pdf(["Sezgisel arama algoritmaları hedefe tahmini uzaklığı kullanır.", "A* algoritması g ve h değerlerini toplar."])
    r = client.post(
        f"/courses/{course['id']}/documents",
        files={"file": ("Hafta 3 Arama.pdf", pdf, "application/pdf")},
        headers=h,
    )
    assert r.status_code == 202, r.text

    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    detail = client.get(f"/courses/{course['id']}", headers=h).json()
    doc = detail["documents"][0]
    assert doc["status"] == "hazir", doc
    assert doc["page_count"] == 2
    assert [t["title"] for t in detail["topics"]] == ["Arama"]
    assert client.get("/courses", headers=h).json()[0]["document_count"] == 1


def test_upload_rejects_other_types(client):
    h = register(client)
    course = client.post("/courses", json={"name": "Ders"}, headers=h).json()
    r = client.post(f"/courses/{course['id']}/documents", files={"file": ("notlar.docx", b"x")}, headers=h)
    assert r.status_code == 400


def test_delete_document_and_course(client, monkeypatch):
    from app import flashcards
    from app.flashcards import NewCard

    from .test_qa import _setup_course

    monkeypatch.setattr(
        flashcards, "generate_cards", lambda groups: [NewCard(g.topic_id, e.chunk_id, "ön", "arka") for g in groups for e in g.excerpts]
    )
    h, course = _setup_course(client, monkeypatch)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    detail = client.get(f"/courses/{course['id']}", headers=h).json()
    doc = detail["documents"][0]
    assert detail["topics"] and client.get(f"/courses/{course['id']}/progress", headers=h).json()["cards"]["total"] == 2

    other = register(client, "baska@ornek.com")
    assert client.delete(f"/documents/{doc['id']}", headers=other).status_code == 404
    assert client.delete(f"/documents/{doc['id']}", headers=h).json() == {"deleted": True}
    detail = client.get(f"/courses/{course['id']}", headers=h).json()
    assert detail["documents"] == [] and detail["topics"] == []
    assert client.get(f"/courses/{course['id']}/progress", headers=h).json()["cards"]["total"] == 0

    assert client.delete(f"/courses/{course['id']}", headers=other).status_code == 404
    assert client.delete(f"/courses/{course['id']}", headers=h).status_code == 200
    assert client.get("/courses", headers=h).json() == []
