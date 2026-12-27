"""6. sürüm: yayındaki denemede çıkan hataların düzeltmeleri. Örnekler o denemenin gerçek çıktılarıdır."""

from pathlib import Path

import pytest

from app import open_questions, summary
from app.extract import extract_pages
from app.open_questions import Grade, PointCheck

POINTS = [
    "BFS'nin üstel bellek karmaşıklığı nedeniyle bellek yetersizliği yaşaması",
    "DFS'nin sonsuz arama uzaylarında tam ve optimal olmaması",
    "Alternatif çözüm olarak Yinelemeli Derinleştirme Araması'nın (IDS) belirlenmesi",
    "IDS'nin derinlik sınırını kademeli artırarak BFS'nin tamlığını DFS'nin düşük bellek kullanımıyla birleştirmesi",
]
ANSWER = (
    "BFS bütün düğümleri bellekte tuttuğu için çok fazla bellek harcar. DFS ise az bellek kullanır ama sonsuz derinlikte "
    "takılıp kalabilir ve bulduğu çözüm en iyisi olmayabilir. İkisinin iyi yönlerini birleştiren algoritma yinelemeli derinleştirmedir."
)
Q1, Q2 = "BFS bütün düğümleri bellekte tuttuğu için çok fazla bellek harcar", "sonsuz derinlikte takılıp kalabilir ve bulduğu çözüm en iyisi olmayabilir"
Q3 = "İkisinin iyi yönlerini birleştiren algoritma yinelemeli derinleştirmedir"


def _grade(monkeypatch, checks, answer=ANSWER, mistakes=(), feedback="Harika, tam cevap!"):
    g = Grade(points=[PointCheck(point=p, quote=q, status=s) for p, q, s in checks], mistakes=list(mistakes), feedback=feedback)
    monkeypatch.setattr(open_questions, "parse", lambda *a, **k: g)
    return open_questions.grade("BFS ve DFS?", "", "", POINTS, answer)


@pytest.mark.parametrize("quote, score", [("derinlik sınırını kademeli artırarak", 75), ("", 75), (Q3, 88)])
def test_unwritten_point_gets_no_full_credit(monkeypatch, quote, score):
    r = _grade(monkeypatch, [(1, Q1, "tam"), (2, Q2, "tam"), (3, Q3, "tam"), (4, quote, "tam")])
    assert r["score"] == score and r["covered"] == POINTS[:3] and POINTS[3] in r["missing"][0]
    assert "Harika" not in r["feedback"] and "3 tanesi" in r["feedback"]  # yorum puanla çelişmez


def test_complete_answer_gets_full_score(monkeypatch):
    more = "derinlik sınırını adım adım artırır; böylece BFS gibi tam olur, DFS gibi az bellek kullanır"
    r = _grade(monkeypatch, [(1, Q1.replace("bellekte", "belekte"), "tam"), (2, Q2 + ".", "tam"), (3, Q3, "tam"), (4, more, "tam")], f"{ANSWER} Bu yöntem {more}.")
    assert r["score"] == 100 and not r["missing"] and r["feedback"] == "Harika, tam cevap!"


def test_quote_split_by_dots_is_found():
    words = open_questions._norm(ANSWER).split()
    assert open_questions._written("BFS bütün düğümleri ... çok fazla bellek harcar", words)
    assert not open_questions._written("BFS bütün düğümleri ... derinlik sınırını artırır", words) and not open_questions._written("...", words)


def test_mistakes_lower_score_and_forgotten_points_count_as_missing(monkeypatch):
    r = _grade(monkeypatch, [(1, Q1, "tam"), (1, Q1, "tam"), (9, Q2, "tam")], mistakes=["DFS her zaman optimaldir."])
    assert r["score"] == 15 and r["missing"][0].startswith("Hatalı:") and len(r["missing"]) == 4


def test_concept_map_letters_are_restored_from_source():
    pdf = Path(__file__).resolve().parents[2] / "demo" / "YapayZeka_Hafta3_Arama.pdf"
    source = " ".join(p.text for p in extract_pages(pdf.read_bytes(), pdf.name)) + " Denetimli ve Denetimsiz Öğrenme, Karar Ağaçları; makine öğrenmesi"
    content = {
        "groups": [{"title": "Makine Ogrenmesi", "topics": [{"title": "x", "concepts": ["Baslangic durumu", "Gecis modeli", "Tamlik", "A* algoritmasi", "BFS", "Yol maliyeti"]}]}],
        "links": [{"label": "Karar agaclari"}],
    }
    out = summary.fix_turkish(content, source)
    assert out["groups"][0]["title"] == "Makine Öğrenmesi"
    assert out["groups"][0]["topics"][0]["concepts"] == ["Başlangıç durumu", "Geçiş modeli", "Tamlık", "A* algoritması", "BFS", "Yol maliyeti"]
    assert out["links"][0]["label"] == "Karar ağaçları"


def test_ambiguous_and_unknown_words_are_untouched():
    out = summary.fix_turkish({"groups": [{"title": "Kar Overfitting İLKE", "topics": []}], "links": []}, "kâr ve kar; ilke")
    assert out["groups"][0]["title"] == "Kar Overfitting İLKE"


def test_half_written_and_inflected_words_are_restored():
    """Sürüm 6'nın yayındaki ilk denemesinde düzelmeden kalan kelimeler."""
    source = "Denetimli ve Denetimsiz Öğrenme; arama algoritma ve algoritması"
    title = "Arama Algoritmalari, Makine Ögrenmesine Giriş, Denetimli ögrenme, uygulanir"
    out = summary.fix_turkish({"groups": [{"title": title, "topics": []}], "links": []}, source)
    assert out["groups"][0]["title"] == "Arama Algoritmaları, Makine Öğrenmesine Giriş, Denetimli öğrenme, uygulanır"


def test_correct_and_foreign_words_are_not_broken():
    source = "öğrenme train optimal model algoritması veri çözüm kural karar ağacı"
    title = "Training Optimali Modeli Öğrenmeyi çözümü Kararlar Algoritması"
    out = summary.fix_turkish({"groups": [{"title": title, "topics": []}], "links": []}, source)
    assert out["groups"][0]["title"] == title
