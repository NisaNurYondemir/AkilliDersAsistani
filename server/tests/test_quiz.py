import random

from app import quiz
from app.quiz import Excerpt, GenQuestion, GenQuiz, validate

from .test_qa import _setup_course

EX = [Excerpt("c1", "t1", 2, "A* f = g + h kullanır."), Excerpt("c2", None, 3, "BFS kuyruk kullanır.")]


def gq(excerpt=1, stem="A* hangi değeri kullanır?", options=None, correct=0):
    return GenQuestion(
        excerpt=excerpt, stem=stem, options=options or ["f = g + h", "g", "h", "f = g - h"],
        correct_index=correct, explanation="Alıntıya göre f = g + h.",
    )


def test_validate_shuffles_and_keeps_correct_answer():
    for seed in range(20):
        [q] = validate(GenQuiz(questions=[gq()]), EX, 4, random.Random(seed))
        assert q.options[q.correct_index] == "f = g + h"
        assert (q.chunk_id, q.topic_id) == ("c1", "t1")


def test_validate_drops_bad_questions():
    bad = [
        gq(excerpt=7),                                  # olmayan alıntı
        gq(stem="Üç şık?", options=["a", "b", "c"]),     # şık sayısı yanlış
        gq(stem="Aynı şık?", options=["a", "a", "b", "c"]),
        gq(stem="Doğru yok?", correct=4),
        gq(stem=" "),
        gq(stem="Metne göre A* nedir?"),
        gq(stem="A* algoritması ____ değerini kullanır."),
        gq(stem="Boşluğa uygun kelimeyi bulun."),
    ]
    good = [gq(), gq()]  # ikincisi tekrar, atılır
    assert len(validate(GenQuiz(questions=bad + good), EX, 4, random.Random(1))) == 1


def test_validate_strips_letters_and_yks_has_five():
    q5 = gq(options=["A) f = g + h", "B) g", "C) h", "D) f", "E) g - h"])
    [q] = validate(GenQuiz(questions=[q5]), EX, 5, random.Random(0))
    assert "f = g + h" in q.options and not any(o.startswith(("A)", "B)")) for o in q.options)
    assert validate(GenQuiz(questions=[gq()]), EX, 5, random.Random(0)) == []
    assert quiz.option_count("yks") == 5 and quiz.option_count("universite") == 4


def _fake_generate(excerpts, count, exam_type, rng=None, **kw):
    n = quiz.option_count(exam_type)
    gen = GenQuiz(questions=[
        gq(excerpt=1 + i % len(excerpts), stem=f"Soru {i}?", options=[f"doğru {i}"] + [f"yanlış {i}-{k}" for k in range(n - 1)])
        for i in range(count)
    ])
    return validate(gen, excerpts, n, random.Random(3))


def _correct(q):
    return next(i for i, o in enumerate(q["options"]) if o.startswith("doğru"))


def test_calisma_mode_reveals_answer_immediately(client, monkeypatch):
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    h, course = _setup_course(client, monkeypatch)
    r = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "mode": "calisma"}, headers=h)
    assert r.status_code == 201, r.text
    z = r.json()
    assert len(z["questions"]) == 5 and all(len(q["options"]) == 4 for q in z["questions"])
    assert all("correct_index" not in q for q in z["questions"])

    q = z["questions"][0]
    r = client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": _correct(q)}, headers=h)
    body = r.json()
    assert body["correct_index"] == _correct(q) and body["explanation"]
    assert body["source"]["file_name"] == "Hafta3.pdf" and body["source"]["page"] >= 1
    # Aynı soru ikinci kez cevaplanamaz
    assert client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": 0}, headers=h).status_code == 409

    q2 = z["questions"][1]
    client.post(f"/quizzes/{z['id']}/questions/{q2['id']}/answer", json={"chosen_index": (_correct(q2) + 1) % 4}, headers=h)
    q3 = z["questions"][2]
    client.post(f"/quizzes/{z['id']}/questions/{q3['id']}/flag", headers=h)
    done = client.post(f"/quizzes/{z['id']}/finish", headers=h).json()
    assert done["score"] == {"correct": 1, "wrong": 1, "blank": 2, "total": 4}  # işaretli soru sayılmaz

    listed = client.get(f"/courses/{course['id']}/quizzes", headers=h).json()
    assert listed[0]["correct"] == 1 and listed[0]["total"] == 5


def test_sinav_mode_hides_answers_until_finish_and_yks_has_five(client, monkeypatch):
    monkeypatch.setattr(quiz, "generate", _fake_generate)
    h, course = _setup_course(client, monkeypatch)
    yks = client.post("/courses", json={"name": "TYT Biyoloji", "exam_type": "yks"}, headers=h).json()
    assert client.post(f"/courses/{yks['id']}/quizzes", json={"count": 5}, headers=h).status_code == 400  # içerik yok

    z = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "mode": "sinav"}, headers=h).json()
    q = z["questions"][0]
    r = client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": 1}, headers=h).json()
    assert "correct_index" not in r and r["chosen_index"] == 1
    # Sınav modunda cevap değiştirilebilir
    client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": _correct(q)}, headers=h)
    assert all("correct_index" not in x for x in client.get(f"/quizzes/{z['id']}", headers=h).json()["questions"])

    done = client.post(f"/quizzes/{z['id']}/finish", headers=h).json()
    assert done["score"]["correct"] == 1 and done["score"]["blank"] == 4
    assert all("correct_index" in x and x["source"] for x in done["questions"])
    assert client.post(f"/quizzes/{z['id']}/questions/{q['id']}/answer", json={"chosen_index": 0}, headers=h).status_code == 409


def test_quiz_topic_filter_and_ownership(client, monkeypatch):
    seen = {}

    def gen(excerpts, count, exam_type, rng=None, **kw):
        seen["topics"] = {e.topic_id for e in excerpts}
        return _fake_generate(excerpts, count, exam_type)

    monkeypatch.setattr(quiz, "generate", gen)
    h, course = _setup_course(client, monkeypatch)
    topic = client.get(f"/courses/{course['id']}", headers=h).json()["topics"][0]
    z = client.post(f"/courses/{course['id']}/quizzes", json={"count": 5, "topic_ids": [topic["id"]]}, headers=h).json()
    assert seen["topics"] == {topic["id"]}
    assert all(q["topic_title"] == "Arama" for q in z["questions"])

    from .test_api import register
    other = register(client, "baska@ornek.com")
    assert client.get(f"/quizzes/{z['id']}", headers=other).status_code == 404
    assert client.get("/quizzes/abc", headers=h).status_code == 404


def test_prompt_carries_difficulty_and_previous_questions():
    p = quiz.build_prompt(EX, 5, 4, "universite", "zor", ["A* nedir?"])
    assert "Zor düzeyde" in p and "- A* nedir?" in p and "TAM OLARAK 4" in p


def test_legitimate_wording_is_kept():
    ok = [gq(stem="Metinden konuşmaya çeviride hangi model uygundur?"), gq(stem="Boşluk karakteri ASCII'de kaçtır?")]
    assert len(validate(GenQuiz(questions=ok), EX, 4, random.Random(0))) == 2
