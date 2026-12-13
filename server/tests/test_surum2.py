from datetime import date, datetime, timedelta, timezone

from app import flashcards, open_questions, plan, quiz, summary
from app.db import connect
from app.flashcards import NewCard
from app.open_questions import GenOpen, Grade
from app.summary import Concept, ConceptMap, DocSummary, KeyPoint, MapEdge, MapNode

from .test_api import register
from .test_qa import _setup_course
from .test_quiz import _correct, _fake_generate

T = [{"id": "a", "title": "A", "level": "zayif"}, {"id": "b", "title": "B", "level": "iyi"},
     {"id": "c", "title": "C", "level": None}, {"id": "d", "title": "D", "level": "orta"}]


def test_plan_weights_weak_topics_and_ends_with_review():
    today = date(2026, 12, 1)
    days = plan.make_plan(today, today + timedelta(days=8), T, {today - timedelta(days=2): 3, today: 2, today + timedelta(days=3): 4})
    assert len(days) == 8 and days[0].date == today and days[-1].review_day
    counts = {t["id"]: 0 for t in T}
    for d in days[:-1]:
        ids = [t["id"] for t in d.topics]
        assert len(ids) == len(set(ids)) and ids
        for i in ids:
            counts[i] += 1
    assert counts["a"] > counts["b"] and all(counts.values())  # zayıf konu daha sık, hepsi en az bir kez
    assert [t["id"] for t in days[-1].topics][0] == "a"
    assert days[0].cards_due == 5 and days[3].cards_due == 4 and days[1].cards_due == 0


def test_plan_short_and_past_exam():
    today = date(2026, 12, 1)
    assert plan.make_plan(today, today, T) == []
    two = plan.make_plan(today, today + timedelta(days=2), T)
    assert len(two) == 2 and not any(d.review_day for d in two)


def test_streaks():
    today = date(2026, 12, 10)
    days = {today, today - timedelta(days=1), today - timedelta(days=2), today - timedelta(days=5)}
    assert plan.streak(days, today) == 3
    assert plan.streak(days - {today}, today) == 2  # bugün henüz çalışılmadı, dünkü seri sürüyor
    assert plan.streak({today - timedelta(days=3)}, today) == 0
    assert plan.longest_streak(days) == 3


def _cards(monkeypatch):
    monkeypatch.setattr(flashcards, "generate_cards", lambda groups: [NewCard(g.topic_id, e.chunk_id, f"ön {e.page}", "arka") for g in groups for e in g.excerpts])


def test_exam_date_plan_and_stats(client, monkeypatch, db_url):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    cid = course["id"]
    assert client.get(f"/courses/{cid}/plan", headers=h).json()["days"] == []
    exam = (datetime.now(timezone.utc) + timedelta(hours=3)).date() + timedelta(days=5)
    assert client.put(f"/courses/{cid}/exam-date", json={"exam_date": exam.isoformat()}, headers=h).status_code == 200
    assert client.get(f"/courses/{cid}", headers=h).json()["exam_date"] == exam.isoformat()
    p = client.get(f"/courses/{cid}/plan", headers=h).json()
    assert p["days_left"] == 5 and len(p["days"]) == 5 and p["days"][0]["is_today"]
    assert p["days"][0]["cards_due"] == 2 and p["days"][-1]["review_day"]
    assert p["days"][0]["topics"][0]["title"] == "Arama"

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
    card = client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json()[0]
    future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    client.post(f"/flashcards/{card['id']}/review", json={"known": False, "reviewed_at": future}, headers=h)
    with connect(db_url) as c:
        r = c.execute("select created_at <= now() as ok from reviews").fetchone()
    assert r["ok"]


def test_offline_cards_and_reminder(client, monkeypatch):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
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
            summary="A* algoritması anlatılıyor.",
            key_points=[KeyPoint(text="f = g + h", page=2), KeyPoint(text="olmayan sayfa", page=99)],
            concepts=[Concept(name="A*", definition="En iyi öncelikli arama.", page=2), Concept(name="a*", definition="tekrar", page=2)],
        )

    monkeypatch.setattr(summary, "parse", fake)
    r = client.post(f"/documents/{doc['id']}/summary", headers=h).json()
    assert "[Sayfa 2]" in seen["prompt"]
    assert r["summary"]["summary"].startswith("A*")
    assert [k["page"] for k in r["summary"]["key_points"]] == [2]
    assert len(r["summary"]["concepts"]) == 1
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
