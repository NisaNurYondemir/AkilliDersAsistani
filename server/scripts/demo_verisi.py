"""Sunum için hazır bir demo hesabı kurar.

Kullanım (server klasöründe, sanal ortam açıkken):
    python -m scripts.demo_verisi

Ne yapar:
- demo/ klasörüne iki örnek ders PDF'i yazar: Hafta 3 (normal) ve Hafta 5 (taranmış, OCR ile okunur).
- demo@ornek.com / demo1234 hesabını (varsa sıfırlayarak) kurar ve "Yapay Zeka (Demo)" dersini oluşturur.
- PDF'leri gerçek yükleme hattından geçirir (metin çıkarma, OCR, parçalama, vektör). Konu başlıkları
  hazır verilir, böylece Gemini anahtarı ya da kotası olmadan da çalışır.
- Her konu için flashcard'lar ve yanlışları olan bitmiş bir sınav ekler; "A* ve sezgisel fonksiyonlar"
  konusu zayıf görünür.

Soru sor ve yeni test üretme özellikleri sunum sırasında Gemini ile canlı çalışır.
"""

import shutil
import sys
from datetime import date
from pathlib import Path

import pymupdf
from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db import connect
from app.embeddings import get_embedder
from app.flashcards import bring_forward
from app.ingest import DocumentRow, process_document
from app.pg_store import PgStore
from app.plan import make_plan
from app.security import hash_password
from app.topics import Topic

from .demo_icerik import HAFTA3, HAFTA5, KARTLAR, KONULAR_HAFTA3, KONULAR_HAFTA5, SINAV

ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = ROOT / "demo"
EMAIL, PASSWORD = "demo@ornek.com", "demo1234"
CSS = "body { font-family: sans-serif; font-size: 12pt; line-height: 1.45; } h1 { font-size: 20pt; } h2 { font-size: 15pt; }"


def build_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for html in pages:
        page = doc.new_page(width=595, height=842)  # A4
        page.insert_htmlbox(pymupdf.Rect(60, 60, 535, 790), html, css=CSS)
    data = doc.tobytes()
    doc.close()
    return data


def scan(pdf: bytes, dpi: int = 150) -> bytes:
    """Metin katmanını atıp her sayfayı gri tonlu resme çevirir (tarayıcıdan çıkmış gibi)."""
    src = pymupdf.open(stream=pdf, filetype="pdf")
    out = pymupdf.open()
    for p in src:
        pix = p.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        new = out.new_page(width=p.rect.width, height=p.rect.height)
        new.insert_image(new.rect, stream=pix.tobytes("png"))
    data = out.tobytes(deflate=True)
    out.close()
    src.close()
    return data


def write_demo_pdfs() -> list[tuple[Path, list[tuple[str, list[int]]]]]:
    DEMO_DIR.mkdir(exist_ok=True)
    h3 = DEMO_DIR / "YapayZeka_Hafta3_Arama.pdf"
    h5 = DEMO_DIR / "YapayZeka_Hafta5_MakineOgrenmesi_TARANMIS.pdf"
    h3.write_bytes(build_pdf(HAFTA3))
    h5.write_bytes(scan(build_pdf(HAFTA5)))
    return [(h3, KONULAR_HAFTA3), (h5, KONULAR_HAFTA5)]


def main() -> None:
    settings = get_settings()
    files = write_demo_pdfs()
    print(f"Demo PDF'leri yazıldı: {DEMO_DIR}")

    with connect(settings.database_url) as conn:
        conn.execute("delete from users where email = %s", (EMAIL,))
        user_id = str(
            conn.execute(
                "insert into users (email, password_hash) values (%s, %s) returning id", (EMAIL, hash_password(PASSWORD))
            ).fetchone()["id"]
        )
        course_id = str(
            conn.execute(
                "insert into courses (user_id, name, exam_type, exam_date) "
                "values (%s, %s, 'universite', current_date + 14) returning id",
                (user_id, "Yapay Zeka (Demo)"),
            ).fetchone()["id"]
        )
    shutil.rmtree(settings.upload_dir / user_id, ignore_errors=True)

    store = PgStore(settings.database_url, settings.upload_dir)
    embedder = get_embedder()
    for path, konular in files:
        rel = f"{user_id}/{course_id}/{path.name}"
        (settings.upload_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, settings.upload_dir / rel)
        with connect(settings.database_url) as conn:
            doc_id = str(
                conn.execute(
                    "insert into documents (course_id, user_id, file_name, storage_path) values (%s, %s, %s, %s) returning id",
                    (course_id, user_id, path.name, rel),
                ).fetchone()["id"]
            )
        print(f"İşleniyor: {path.name} ...")
        topics = [Topic(title=t, pages=p) for t, p in konular]
        process_document(DocumentRow(doc_id, course_id, user_id, path.name, rel), store, embedder, lambda pages, name, t=topics: t)
        with connect(settings.database_url) as conn:
            row = conn.execute("select status, error from documents where id = %s", (doc_id,)).fetchone()
        if row["status"] != "hazir":
            sys.exit(f"{path.name} işlenemedi: {row['error']}")

    with connect(settings.database_url) as conn:
        first_chunk = {
            r["title"]: (str(r["topic_id"]), str(r["chunk_id"]))
            for r in conn.execute(
                "select distinct on (t.id) t.id as topic_id, t.title, c.id as chunk_id from topics t "
                "join chunks c on c.topic_id = t.id where t.course_id = %s order by t.id, c.page, c.id",
                (course_id,),
            ).fetchall()
        }

        for title, cards in KARTLAR.items():
            topic_id, chunk_id = first_chunk[title]
            for i, (front, back) in enumerate(cards):
                # Birkaç kart daha önce öğrenilmiş gibi görünsün.
                learned = title in ("BFS, DFS ve IDS", "Düzgün maliyetli arama") and i == 0
                conn.execute(
                    "insert into flashcards (course_id, user_id, topic_id, chunk_id, front, back, known_streak, due_at) "
                    "values (%s, %s, %s, %s, %s, %s, %s, now() + %s * interval '1 day')",
                    (course_id, user_id, topic_id, chunk_id, front, back, 3 if learned else 0, 7 if learned else 0),
                )

        topics = conn.execute("select id::text as id, null as level from topics where course_id = %s order by position", (course_id,)).fetchall()
        settings_ = {"study_days": 10, "review_days": 4, "topic_days": 7}
        conn.execute(
            "insert into study_plans (course_id, user_id, settings, days) values (%s, %s, %s, %s)",
            (course_id, user_id, Jsonb(settings_), Jsonb(make_plan(date.today(), 10, 4, 7, topics))),
        )

        quiz_id = conn.execute(
            "insert into quizzes (course_id, user_id, mode, created_at, finished_at) "
            "values (%s, %s, 'sinav', now() - interval '1 day', now() - interval '1 day' + interval '12 minutes') returning id",
            (course_id, user_id),
        ).fetchone()["id"]
        for pos, (title, stem, options, correct, chosen, explanation) in enumerate(SINAV):
            topic_id, chunk_id = first_chunk[title]
            conn.execute(
                "insert into questions (quiz_id, user_id, topic_id, chunk_id, position, stem, options, correct_index, explanation, chosen_index, answered_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now() - interval '1 day' + %s * interval '1 minute')",
                (quiz_id, user_id, topic_id, chunk_id, pos, stem, Jsonb(options), correct, explanation, chosen, pos + 1),
            )

        # İlerleme panelinde seri ve haftalık grafik dolu görünsün: son günlerde kart tekrarları.
        card_ids = [r["id"] for r in conn.execute("select id from flashcards where course_id = %s order by id", (course_id,)).fetchall()]
        for days_ago, count in ((5, 6), (4, 4), (3, 8), (2, 5), (1, 7)):
            for j in range(count):
                conn.execute(
                    "insert into reviews (user_id, course_id, card_id, known, created_at) "
                    "values (%s, %s, %s, %s, now() - %s * interval '1 day' + %s * interval '1 minute')",
                    (user_id, course_id, card_ids[(days_ago * 7 + j) % len(card_ids)], j % 4 != 3, days_ago, j),
                )
        wrong = {first_chunk[t][0] for t, _, _, c, ch, _ in SINAV if c != ch}
        bring_forward(conn, user_id, list(wrong))

    print()
    print("Demo hazır.")
    print(f"  Giriş: {EMAIL} / {PASSWORD}")
    print("  Ders: Yapay Zeka (Demo) - 2 dosya (biri taranmış), 7 konu, flashcard'lar, 1 bitmiş sınav, 5 günlük çalışma serisi, sınav 14 gün sonra, 10+4 günlük plan")
    print("  Zayıf konu: A* ve sezgisel fonksiyonlar")


if __name__ == "__main__":
    main()
