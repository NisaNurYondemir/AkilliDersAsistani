from datetime import date, datetime, timedelta, timezone

import pytest

from app import flashcards, open_questions, plan, quiz, summary
from app.db import connect
from app.flashcards import NewCard
from app.open_questions import GenOpen, Grade
from app.summary import Concept, ConceptMap, DocSummary, KeyPoint, MapEdge, MapNode, Section

from .test_api import register
from .test_qa import _setup_course
from .test_quiz import _correct, _fake_generate

T = [{"id": i, "level": lv} for i, lv in (("a", "iyi"), ("b", "zayif"), ("c", None), ("d", "orta"), ("e", None))]


def test_plan_ten_days_study_four_days_review():
    days = plan.make_plan(date(2026, 12, 1), 10, 4, 5, T)
    assert [d["kind"] for d in days] == ["calisma"] * 5 + ["test"] * 5 + ["tekrar"] * 4
    assert (days[0]["date"], days[-1]["date"]) == ("2026-12-01", "2026-12-14")
    assert [d["topic_ids"] for d in days[:5]] == [["a"], ["b"], ["c"], ["d"], ["e"]]  # ders sırası
    assert days[5]["topic_ids"][0] == "b"  # testler zayıf konudan başlar
    review = [t for d in days[10:] for t in d["topic_ids"]]
    assert set(review) == set("abcde") and review[0] == "b"


def test_plan_few_and_many_topics():
    start = date(2026, 12, 1)
    assert [d["topic_ids"] for d in plan.make_plan(start, 4, 0, 4, T[:2])] == [["a"], ["a"], ["b"], ["b"]]
    many = [{"id": str(i), "level": None} for i in range(20)]
    days = plan.make_plan(start, 3, 1, 3, many)
    assert sum(len(d["topic_ids"]) for d in days[:3]) == 20 and max(len(d["topic_ids"]) for d in days[:3]) == 7
    assert len(days[3]["topic_ids"]) == 20


@pytest.mark.parametrize("args", [(0, 1, 1, T), (3, 0, 4, T), (3, 0, 2, []), (170, 20, 5, T)])
def test_plan_rejects_bad_settings(args):
    with pytest.raises(ValueError):
        plan.make_plan(date(2026, 12, 1), *args)


def test_streaks():
    today = date(2026, 12, 10)
    days = {today, today - timedelta(days=1), today - timedelta(days=2), today - timedelta(days=5)}
    assert plan.streak(days, today) == 3
    assert plan.streak(days - {today}, today) == 2  # bugün henüz çalışılmadı, dünkü seri sürüyor
    assert plan.streak({today - timedelta(days=3)}, today) == 0
    assert plan.longest_streak(days) == 3


def _cards(monkeypatch):
    monkeypatch.setattr(flashcards, "generate_cards", lambda groups: [NewCard(g.topic_id, e.chunk_id, f"ön {e.page}", "arka") for g in groups for e in g.excerpts])


def test_plan_is_saved_and_editable(client, monkeypatch):
    h, course = _setup_course(client, monkeypatch)
    url = f"/courses/{course['id']}/plan"
    p = client.get(url, headers=h).json()
    assert p["settings"] is None and p["days"] == []
    assert client.put(f"{url}/days", json={"days": [{"date": p["today"], "kind": "bos"}]}, headers=h).status_code == 404
    assert client.post(url, json={"study_days": 2, "review_days": 1, "topic_days": 5}, headers=h).status_code == 400

    p = client.post(url, json={"study_days": 3, "review_days": 2, "topic_days": 1}, headers=h).json()
    assert [d["kind"] for d in p["days"]] == ["calisma", "test", "test", "tekrar", "tekrar"]
    days = p["days"]
    days[0]["done"] = True
    days[1] |= {"kind": "bos", "topic_ids": []}
    days[2]["topic_ids"].append("00000000-0000-0000-0000-000000000000")  # var olmayan konu görünmez
    saved = client.put(f"{url}/days", json={"days": days}, headers=h).json()["days"]
    assert saved[0]["done"] and saved[1]["kind"] == "bos" and len(saved[2]["topic_ids"]) == 1
    assert client.get(url, headers=h).json()["days"] == saved
    assert client.put(f"{url}/days", json={"days": [days[0], days[0]]}, headers=h).status_code == 400
    other = register(client, "baska@ornek.com")
    assert client.get(url, headers=other).status_code == 404
    assert client.delete(url, headers=h).json() == {"deleted": True}
    assert client.get(url, headers=h).json()["settings"] is None


def test_exam_date_and_stats(client, monkeypatch, db_url):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    cid = course["id"]
    client.post(f"/courses/{cid}/flashcards/generate", headers=h)
    exam = (datetime.now(timezone.utc) + timedelta(days=5)).date()
    assert client.put(f"/courses/{cid}/exam-date", json={"exam_date": exam.isoformat()}, headers=h).status_code == 200
    assert client.get(f"/courses/{cid}", headers=h).json()["exam_date"] == exam.isoformat()

    s = client.get(f"/courses/{cid}/stats", headers=h).json()
    assert s["streak"] == 0 and s["this_week"]["questions"] == 0 and len(s["days"]) == 7

    monkeypatch.setattr(quiz, "generate", _fake_generate)
    z = client.post(f"/courses/{cid}/quizzes", json={"count": 5}, headers=h).json()
    for i, q in enumerate(z["questions"][:4]):
        client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": _correct(q) if i < 3 else (_correct(q) + 1) % 4}, headers=h)
    card = client.get(f"/courses/{cid}/flashcards/due", headers=h).json()[0]
    client.post(f"/flashcards/{card['id']}/review", json={"known": True}, headers=h)
    # Dün çevrimdışı yapılmış bir tekrar
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    client.post(f"/flashcards/{card['id']}/review", json={"known": True, "reviewed_at": yesterday.isoformat()}, headers=h)

    s = client.get(f"/courses/{cid}/stats", headers=h).json()
    assert s["studied_today"] and s["streak"] == 2
    assert s["this_week"]["questions"] == 4 and s["this_week"]["correct"] == 3 and s["this_week"]["accuracy"] == 75
    assert s["this_week"]["cards"] == 2 and s["days"][-1]["questions"] == 4
    assert s["topics"][0]["answered"] == 4


def test_review_rejects_future_time(client, monkeypatch, db_url):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    card = client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json()[0]
    future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    client.post(f"/flashcards/{card['id']}/review", json={"known": False, "reviewed_at": future}, headers=h)
    with connect(db_url) as c:
        r = c.execute("select created_at <= now() as ok from reviews").fetchone()
    assert r["ok"]


def test_offline_cards_and_reminder(client, monkeypatch):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    cards = client.get(f"/courses/{course['id']}/flashcards/offline", headers=h).json()
    assert len(cards) == 2 and cards[0]["due_at"] and cards[0]["source"]["file_name"] == "Hafta3.pdf"
    at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    r = client.get("/me/reminder", params={"at": at}, headers=h).json()
    assert r["total"] == 2 and r["courses"][0]["name"] == "Yapay Zeka"
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert client.get("/me/reminder", params={"at": past}, headers=h).json()["total"] == 0


def test_document_summary(client, monkeypatch):
    h, course = _setup_course(client, monkeypatch)
    doc = client.get(f"/courses/{course['id']}", headers=h).json()["documents"][0]
    assert client.get(f"/documents/{doc['id']}/summary", headers=h).json()["summary"] is None
    seen = {}

    def fake(prompt, schema, **k):
        seen["prompt"] = prompt
        return DocSummary(
            course="Yapay Zeka",
            summary="A* algoritması anlatılıyor.",
            sections=[Section(title="A*", page=2, text="Maliyet ve tahmin toplanır.", extra="Harita uygulamaları buna benzer çalışır.")],
            key_points=[KeyPoint(text="f = g + h", page=2), KeyPoint(text="olmayan sayfa", page=99)],
            concepts=[Concept(name="A*", definition="En iyi öncelikli arama.", page=2), Concept(name="a*", definition="tekrar", page=2)],
        )

    monkeypatch.setattr(summary, "parse", fake)
    r = client.post(f"/documents/{doc['id']}/summary", headers=h).json()
    assert "[Sayfa 2]" in seen["prompt"]
    assert r["summary"]["summary"].startswith("A*")
    assert [k["page"] for k in r["summary"]["key_points"]] == [2]
    assert len(r["summary"]["concepts"]) == 1
    assert r["summary"]["course"] == "Yapay Zeka" and r["summary"]["sections"][0]["extra"].startswith("Harita")
    assert client.get(f"/documents/{doc['id']}/summary", headers=h).json()["summary"]["concepts"][0]["name"] == "A*"
    other = register(client, "baska@ornek.com")
    assert client.post(f"/documents/{doc['id']}/summary", headers=other).status_code == 404


def test_clean_concept_map():
    topics = [("t-a", "Arama"), ("t-b", "Öğrenme")]
    m = ConceptMap(
        nodes=[MapNode(id="x1", label="Arama", kind="konu", topic=1), MapNode(id="x2", label="Öğrenme", kind="konu", topic=2),
               MapNode(id="x3", label="A*", kind="kavram"), MapNode(id="x4", label="arama", kind="kavram"),
               MapNode(id="x5", label="Konu 9", kind="konu", topic=9)],
        edges=[MapEdge(source="x3", target="x1", label="bir yöntemidir"), MapEdge(source="x3", target="x1", label="tekrar"),
               MapEdge(source="x1", target="x1", label="kendine"), MapEdge(source="x9", target="x1", label="yok"),
               MapEdge(source="x4", target="x2", label="ile ilişkili")],
    )
    out = summary.clean_map(m, topics)
    labels = [n["label"] for n in out["nodes"]]
    assert labels[:2] == ["Arama", "Öğrenme"] and "A*" in labels
    assert out["nodes"][0]["topic_id"] == "t-a"
    pairs = {(e["source"], e["target"]) for e in out["edges"]}
    assert pairs == {("c3", "t1"), ("t1", "t2")}


def test_concept_map_endpoint(client, monkeypatch):
    from app import main
    from app.topics import Topic

    monkeypatch.setattr(summary, "parse", lambda p, s, **k: ConceptMap(
        nodes=[MapNode(id="k", label="Sezgisel", kind="kavram")], edges=[MapEdge(source="k", target="x", label="?")]))
    h, course = _setup_course(client, monkeypatch)
    # tek konulu ders: harita için yetersiz
    assert client.post(f"/courses/{course['id']}/concept-map", headers=h).status_code == 400
    monkeypatch.setattr(main, "extract_topics", lambda pages, name: [Topic(title="Giriş", pages=[1]), Topic(title="A*", pages=[2])])
    from .fixtures import make_pdf
    c2 = client.post("/courses", json={"name": "İkinci"}, headers=h).json()
    client.post(f"/courses/{c2['id']}/documents", files={"file": ("x.pdf", make_pdf(["Giriş sayfası yeterince uzun bir metin içerir.", "A* algoritması f = g + h kullanır, arama yapar."]), "application/pdf")}, headers=h)
    r = client.post(f"/courses/{c2['id']}/concept-map", headers=h).json()
    assert [n["label"] for n in r["map"]["nodes"]] == ["Giriş", "A*", "Sezgisel"]
    assert client.get(f"/courses/{c2['id']}/concept-map", headers=h).json()["map"]["edges"] == []


def test_open_question_flow_counts_for_topic(client, monkeypatch, db_url):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    client.post(f"/courses/{course['id']}/flashcards/generate", headers=h)
    prompts = []

    def fake(prompt, schema, **k):
        prompts.append(prompt)
        if schema is GenOpen:
            return GenOpen(excerpt=1, question="A* nasıl çalışır?", reference="f = g + h en küçük düğüm seçilir.", key_points=["f = g + h", "en küçük f"])
        return Grade(score=140, feedback="İyi.", covered=["f = g + h"], missing=["en küçük f"])

    monkeypatch.setattr(open_questions, "parse", fake)
    q = client.post(f"/courses/{course['id']}/open-questions", json={}, headers=h).json()
    assert q["question"] == "A* nasıl çalışır?" and "reference" not in q and q["score"] is None

    r = client.post(f"/open-questions/{q['id']}/answer", json={"answer": "g ile h toplanır, f en küçük olan seçilir."}, headers=h).json()
    assert r["score"] == 100 and r["missing"] == ["en küçük f"] and r["reference"] and r["source"]["file_name"] == "Hafta3.pdf"
    assert "<ogrenci_cevabi>" in prompts[-1]
    assert client.post(f"/open-questions/{q['id']}/answer", json={"answer": "tekrar"}, headers=h).status_code == 409

    # Kısa cevap en fazla 20 puan alır ve konu kartlarını öne alır
    q2 = client.post(f"/courses/{course['id']}/open-questions", json={}, headers=h).json()
    with connect(db_url) as c:
        c.execute("update flashcards set due_at = now() + interval '30 days'")
    r2 = client.post(f"/open-questions/{q2['id']}/answer", json={"answer": "bilmiyorum"}, headers=h).json()
    assert r2["score"] == 20
    with connect(db_url) as c:
        assert c.execute("select count(*) as n from flashcards where due_at > now() + interval '2 days'").fetchone()["n"] == 0

    prog = client.get(f"/courses/{course['id']}/progress", headers=h).json()
    assert prog["topics"][0]["answered"] == 2 and prog["topics"][0]["correct"] == 1
    listed = client.get(f"/courses/{course['id']}/open-questions", headers=h).json()
    assert len(listed) == 2
    other = register(client, "baska@ornek.com")
    assert client.get(f"/open-questions/{q['id']}", headers=other).status_code == 404
