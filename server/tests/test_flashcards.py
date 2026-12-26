from app import flashcards, quiz
from app.db import connect
from app.flashcards import GenCard, GenCards, NewCard, TopicGroup, build_prompt, validate
from app.main import level
from app.quiz import Excerpt

from .test_qa import _setup_course
from .test_quiz import _correct, _fake_generate


def test_level_thresholds():
    assert level(0, 0) is None
    assert level(5, 10) == "zayif"
    assert level(6, 10) == "orta" and level(8, 10) == "orta"
    assert level(9, 10) == "iyi"


def test_validate_cards_maps_excerpts_to_topics():
    g1 = TopicGroup("t1", "Arama", [Excerpt("c1", "t1", 2, "A* f = g + h"), Excerpt("c2", "t1", 3, "BFS kuyruk")])
    g2 = TopicGroup("t2", "Mantık", [Excerpt("c3", "t2", 7, "Önermeler")])
    prompt, numbered = build_prompt([g1, g2])
    assert "### Konu: Mantık" in prompt and "[3] (sayfa 7)" in prompt
    gen = GenCards(cards=[
        GenCard(excerpt=1, front="A* hangi değeri kullanır?", back="f = g + h"),
        GenCard(excerpt=3, front="Önerme nedir?", back="Doğru ya da yanlış olan ifade."),
        GenCard(excerpt=9, front="Olmayan alıntı", back="x"),
        GenCard(excerpt=2, front="a* HANGİ değeri kullanır?", back="tekrar"),
        GenCard(excerpt=2, front="", back="boş"),
    ])
    cards = validate(gen, numbered)
    assert [(c.topic_id, c.chunk_id) for c in cards] == [("t1", "c1"), ("t2", "c3")]


def _fake_cards(groups):
    return [NewCard(g.topic_id, e.chunk_id, f"{g.title} kart {i}", f"Cevap {i}") for g in groups for i, e in enumerate(g.excerpts)]


def _with_cards(client, monkeypatch):
    monkeypatch.setattr(flashcards, "generate_cards", _fake_cards)
    h, course = _setup_course(client, monkeypatch)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    return h, course


def test_cards_generated_on_demand_with_source(client, monkeypatch):
    h, course = _with_cards(client, monkeypatch)
    prog = client.get(f"/courses/{course['id']}/progress", headers=h).json()
    assert prog["cards"]["total"] == 2 and prog["cards"]["due"] == 2 and prog["cards"]["running"] is False
    assert prog["topics"][0]["cards"] == 2 and prog["topics"][0]["level"] is None
    due = client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json()
    assert due[0]["topic_title"] == "Arama" and due[0]["source"]["file_name"] == "Hafta3.pdf"
    # Kartı olan konu için tekrar üretilmez
    assert client.post(f"/courses/{course['id']}/flashcards/generate", headers=h).json()["started"] is False


def test_generate_endpoint_and_llm_error(client, monkeypatch):
    from app.llm import LLMError

    h, course = _setup_course(client, monkeypatch)  # kartsız (üretici boş döner)

    def boom(groups):
        raise LLMError("Kota doldu")

    monkeypatch.setattr(flashcards, "generate_cards", boom)
    assert client.post(f"/courses/{course['id']}/flashcards/generate", headers=h).json()["started"] is True
    assert client.get(f"/courses/{course['id']}/progress", headers=h).json()["cards"]["error"] == "Kota doldu"

    monkeypatch.setattr(flashcards, "generate_cards", _fake_cards)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    cards = client.get(f"/courses/{course['id']}/progress", headers=h).json()["cards"]
    assert cards["total"] == 2 and cards["error"] is None


def test_review_three_known_means_learned(client, monkeypatch, db_url):
    h, course = _with_cards(client, monkeypatch)
    card = client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json()[0]
    r = client.post(f"/flashcards/{card['id']}/review", json={"known": False}, headers=h).json()
    assert r["known_streak"] == 0 and not r["learned"]
    for streak in (1, 2, 3):
        with connect(db_url) as c:  # kartı yeniden vadesine getir
            c.execute("update flashcards set due_at = now() where id = %s", (card["id"],))
        r = client.post(f"/flashcards/{card['id']}/review", json={"known": True}, headers=h).json()
        assert r["known_streak"] == streak
    assert r["learned"] is True
    prog = client.get(f"/courses/{course['id']}/progress", headers=h).json()
    assert prog["cards"]["learned"] == 1 and prog["topics"][0]["learned"] == 1
    assert client.post("/flashcards/abc/review", json={"known": True}, headers=h).status_code == 404


def test_wrong_answer_marks_topic_weak_and_brings_cards_back(client, monkeypatch, db_url):
    h, course = _with_cards(client, monkeypatch)
    with connect(db_url) as c:  # tüm kartlar öğrenilmiş ve ileri tarihli olsun
        c.execute("update flashcards set known_streak = 3, due_at = now() + interval '30 days'")
    assert client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json() == []

    monkeypatch.setattr(quiz, "generate", _fake_generate)
    z = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "mode": "calisma"}, headers=h).json()
    for q in z["questions"]:
        client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": (_correct(q) + 1) % 4}, headers=h)

    prog = client.get(f"/courses/{course['id']}/progress", headers=h).json()
    assert prog["topics"][0]["level"] == "zayif" and prog["topics"][0]["accuracy"] == 0
    assert [t["title"] for t in prog["weak"]] == ["Arama"]
    with connect(db_url) as c:
        rows = c.execute("select known_streak, due_at <= now() + interval '1 day' as soon from flashcards").fetchall()
    assert all(r["known_streak"] == 0 and r["soon"] for r in rows)

    # Zayıf konulardan test
    seen = {}

    def gen(excerpts, count, exam_type, rng=None, **kw):
        seen["n"] = len(excerpts)
        return _fake_generate(excerpts, count, exam_type)

    monkeypatch.setattr(quiz, "generate", gen)
    r = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "focus_weak": True}, headers=h)
    assert r.status_code == 201 and seen["n"] >= 1


def test_focus_weak_without_weak_topics(client, monkeypatch):
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    h, course = _setup_course(client, monkeypatch)
    r = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "focus_weak": True}, headers=h)
    assert r.status_code == 400 and "zayıf" in r.json()["detail"]


def test_sinav_finish_brings_cards_forward(client, monkeypatch, db_url):
    h, course = _with_cards(client, monkeypatch)
    with connect(db_url) as c:
        c.execute("update flashcards set due_at = now() + interval '30 days'")
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    z = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "mode": "sinav"}, headers=h).json()
    q = z["questions"][0]
    client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": (_correct(q) + 1) % 4}, headers=h)
    with connect(db_url) as c:
        assert c.execute("select count(*) as n from flashcards where due_at > now() + interval '2 days'").fetchone()["n"] == 2
    client.post(f"/quizzes/{z['id']}/finish", headers=h)
    with connect(db_url) as c:
        assert c.execute("select count(*) as n from flashcards where due_at > now() + interval '2 days'").fetchone()["n"] == 0


def test_due_cards_topic_filter(client, monkeypatch):
    h, course = _with_cards(client, monkeypatch)
    topic = client.get(f"/courses/{course['id']}", headers=h).json()["topics"][0]
    assert len(client.get(f"/courses/{course['id']}/flashcards/due?topics={topic['id']}", headers=h).json()) == 2
    other = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/courses/{course['id']}/flashcards/due?topics={other}", headers=h).json() == []
    assert client.get(f"/courses/{course['id']}/flashcards/due?topics=x", headers=h).status_code == 400
