from datetime import date, datetime, timedelta, timezone

import pytest

from app import flashcards, open_questions, plan, quiz, summary
from app.db import connect
from app.flashcards import NewCard
from app.open_questions import GenOpen, Grade, PointCheck
from app.summary import Concept, ConceptMap, DocSummary, KeyPoint, MapGroup, MapLink, MapTopic, Section

from .conftest import make_quiz, run_job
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
    run_job(client, h, cid, "kart")
    exam = (datetime.now(timezone.utc) + timedelta(days=5)).date()
    assert client.put(f"/courses/{cid}/exam-date", json={"exam_date": exam.isoformat()}, headers=h).status_code == 200
    assert client.get(f"/courses/{cid}", headers=h).json()["exam_date"] == exam.isoformat()

    s = client.get(f"/courses/{cid}/stats", headers=h).json()
    assert s["streak"] == 0 and s["this_week"]["questions"] == 0 and len(s["days"]) == 7

    monkeypatch.setattr(quiz, "generate", _fake_generate)
    z = make_quiz(client, h, cid, count=5)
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
    run_job(client, h, course['id'], "kart")
    card = client.get(f"/courses/{course['id']}/flashcards/due", headers=h).json()[0]
    future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    client.post(f"/flashcards/{card['id']}/review", json={"known": False, "reviewed_at": future}, headers=h)
    with connect(db_url) as c:
        r = c.execute("select created_at <= now() as ok from reviews").fetchone()
    assert r["ok"]


def test_offline_cards_and_reminder(client, monkeypatch):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    run_job(client, h, course['id'], "kart")
    cards = client.get(f"/courses/{course['id']}/flashcards/offline", headers=h).json()
    assert len(cards) == 2 and cards[0]["due_at"] and cards[0]["source"]["file_name"] == "Hafta3.pdf"
    at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    r = client.get("/me/reminder", params={"at": at}, headers=h).json()
    assert r["message"]["body"] == "Yapay Zeka: 2 flashcard seni bekliyor."
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert client.get("/me/reminder", params={"at": past}, headers=h).json()["message"] is None


def _two_topic_course(client, monkeypatch, h):
    from app import main
    from app.topics import Topic

    from .fixtures import make_pdf

    monkeypatch.setattr(main, "extract_topics", lambda pages, name: [Topic(title="Giriş", pages=[1]), Topic(title="A*", pages=[2])])
    c = client.post("/courses", json={"name": "İkinci"}, headers=h).json()
    pdf = make_pdf(["Giriş sayfası yeterince uzun bir metin içerir.", "A* algoritması f = g + h kullanır, arama yapar."])
    for name in ("x.pdf", "y.pdf"):
        client.post(f"/courses/{c['id']}/documents", files={"file": (name, pdf, "application/pdf")}, headers=h)
    return c["id"], client.get(f"/courses/{c['id']}", headers=h).json()


def test_summary_of_several_sources(client, monkeypatch):
    h, _ = _setup_course(client, monkeypatch)
    cid, detail = _two_topic_course(client, monkeypatch, h)
    ids = [d["id"] for d in detail["documents"]]
    seen = {}

    def fake(prompt, schema, **k):
        seen["prompt"] = prompt
        return DocSummary(
            course="Yapay Zeka",
            summary="A* algoritması anlatılıyor.",
            sections=[Section(title="A*", source=2, page=2, text="Maliyet ve tahmin toplanır.", extra="Harita uygulamaları buna benzer çalışır.")],
            key_points=[KeyPoint(text="f = g + h", page=2), KeyPoint(text="olmayan sayfa", page=99), KeyPoint(text="olmayan kaynak", source=7, page=1)],
            concepts=[Concept(name="A*", definition="En iyi öncelikli arama.", page=2), Concept(name="a*", definition="tekrar", page=2)],
        )

    monkeypatch.setattr(summary, "parse", fake)
    job = run_job(client, h, cid, "ozet", document_ids=ids, length="uzun")
    r = client.get(f"/summaries/{job['result']['summary_id']}", headers=h).json()
    assert "### Kaynak 2: " in seen["prompt"] and "Ayrıntılı özet" in seen["prompt"]
    assert r["length"] == "uzun" and [d["id"] for d in r["documents"]] == ids
    assert r["summary"]["sections"][0]["document_id"] == ids[1]
    assert [k["page"] for k in r["summary"]["key_points"]] == [2] and len(r["summary"]["concepts"]) == 1
    assert len(client.get(f"/courses/{cid}/summaries", headers=h).json()) == 1
    other = register(client, "baska@ornek.com")
    assert client.get(f"/summaries/{r['id']}", headers=other).status_code == 404
    # Kaynağı silinen özet de kalkar
    client.delete(f"/documents/{ids[0]}", headers=h)
    assert client.get(f"/courses/{cid}/summaries", headers=h).json() == []


def test_clean_concept_map_places_every_topic_once():
    topics = [{"id": "t-a", "title": "Arama"}, {"id": "t-b", "title": "Öğrenme"}, {"id": "t-c", "title": "Mantık"}]
    m = ConceptMap(
        groups=[MapGroup(title="Temeller", topics=[MapTopic(topic=1, concepts=["A*", "A*", " "]), MapTopic(topic=9)]), MapGroup(title="Tekrar", topics=[MapTopic(topic=1)]),
                MapGroup(title="Öğrenme", topics=[MapTopic(topic=2)])],
        links=[MapLink(source=1, target=2, label="kullanır"), MapLink(source=2, target=1, label="tekrar"), MapLink(source=1, target=1, label="kendine"), MapLink(source=1, target=9, label="yok")],
    )
    out = summary.clean_map(m, topics)
    assert [(g["title"], [t["topic_id"] for t in g["topics"]]) for g in out["groups"]] == [("Temeller", ["t-a"]), ("Öğrenme", ["t-b"]), ("Diğer konular", ["t-c"])]
    assert out["groups"][0]["topics"][0]["concepts"] == ["A*"]
    assert out["links"] == [{"source": "t-a", "target": "t-b", "label": "kullanır"}]


def test_concept_map_job_and_old_format(client, monkeypatch, db_url):
    from psycopg.types.json import Jsonb

    monkeypatch.setattr(summary, "parse", lambda p, s, **k: ConceptMap(groups=[MapGroup(title="Arama", topics=[MapTopic(topic=1, concepts=["Sezgisel"])])]))
    h, course = _setup_course(client, monkeypatch)
    assert "en az iki konu" in run_job(client, h, course["id"], "harita")["error"]  # tek konulu ders
    cid, detail = _two_topic_course(client, monkeypatch, h)
    assert run_job(client, h, cid, "harita")["status"] == "hazir"
    m = client.get(f"/courses/{cid}/concept-map", headers=h).json()["map"]
    assert sum(len(g["topics"]) for g in m["groups"]) == len(detail["topics"])
    # Önceki sürümde kaydedilmiş harita yeni düzende açılır
    t = detail["topics"][0]
    old = {"nodes": [{"id": "t1", "label": t["title"], "kind": "konu", "topic_id": t["id"]}, {"id": "c2", "label": "Sezgisel", "kind": "kavram", "topic_id": None}],
           "edges": [{"source": "c2", "target": "t1", "label": "parçasıdır"}]}
    with connect(db_url) as c:
        c.execute("update concept_maps set content = %s where course_id = %s", (Jsonb(old), cid))
    m = client.get(f"/courses/{cid}/concept-map", headers=h).json()["map"]
    assert m["groups"][0]["topics"][0]["concepts"] == ["Sezgisel"]


def test_open_question_flow_counts_for_topic(client, monkeypatch, db_url):
    _cards(monkeypatch)
    h, course = _setup_course(client, monkeypatch)
    run_job(client, h, course['id'], "kart")
    prompts = []

    def fake(prompt, schema, **k):
        prompts.append(prompt)
        if schema is GenOpen:
            return GenOpen(excerpt=1, question="A* nasıl çalışır?", reference="f = g + h en küçük düğüm seçilir.", key_points=["f = g + h", "en küçük f"])
        if "bilmiyorum" in prompt:
            return Grade(points=[PointCheck(point=1, quote="bilmiyorum", status="tam"), PointCheck(point=2, status="yok")], feedback="Eksik.")
        return Grade(points=[PointCheck(point=1, quote="g ile h toplanır", status="tam"), PointCheck(point=2, quote="f en küçük olan", status="kismi")], feedback="İyi.")

    monkeypatch.setattr(open_questions, "parse", fake)
    q = client.get(f"/open-questions/{run_job(client, h, course['id'], 'acik')['result']['question_id']}", headers=h).json()
    assert q["question"] == "A* nasıl çalışır?" and "reference" not in q and q["score"] is None

    r = client.post(f"/open-questions/{q['id']}/answer", json={"answer": "g ile h toplanır, f en küçük olan seçilir."}, headers=h).json()
    assert r["score"] == 75 and r["covered"] == ["f = g + h"] and r["missing"] == ["Kısmen yazdın: en küçük f"] and r["reference"] and r["source"]["file_name"] == "Hafta3.pdf"
    assert "<ogrenci_cevabi>" in prompts[-1]
    assert client.post(f"/open-questions/{q['id']}/answer", json={"answer": "tekrar"}, headers=h).status_code == 409

    # Kısa cevap en fazla 20 puan alır ve konu kartlarını öne alır
    q2 = client.get(f"/open-questions/{run_job(client, h, course['id'], 'acik')['result']['question_id']}", headers=h).json()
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
