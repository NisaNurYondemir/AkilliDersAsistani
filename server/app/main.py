import logging
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .auth import User, get_current_user
from .config import Settings, get_settings
from .db import get_conn
from .embeddings import get_embedder
from .ingest import DocumentRow, process_document
from .llm import LLMError
from .pages import render_page
from . import flashcards as cards_mod
from .qa import Answer, Turn, answer
from .retrieval import search
from .pg_store import PgStore, read_file
from .security import create_token, hash_password, verify_password
from .topics import extract_topics
from . import ahead, bank, daily, push
from .usage import charge_ai, charge_chat

log = logging.getLogger(__name__)
GUEST_DOMAIN = "misafir.local"
GUEST_DAYS = 7

# İlk şema (001) boş veritabanında bir kez çalışır: bilgisayarda Docker, internette sunucu çalıştırır.
# Sonraki sürümlerin değişiklikleri tekrar çalıştırılabilir dosyalarda durur ve her açılışta uygulanır.
SCHEMA_FILE, *MIGRATION_FILES = sorted((Path(__file__).resolve().parents[2] / "db" / "init").glob("00[1-9]_*.sql"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        from .db import connect

        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            if conn.execute("select to_regclass('public.users')").fetchone()[0] is None:
                conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        with connect() as conn:
            for f in MIGRATION_FILES:
                conn.execute(f.read_text(encoding="utf-8"))
            # Sunucu işlem sürerken kapandıysa dosya yarım kalmıştır; öğrenci tek dokunuşla yeniden başlatabilir.
            conn.execute("delete from chunks c using documents d where d.id = c.document_id and d.status in ('yukleniyor', 'okunuyor', 'konular')")
            conn.execute("delete from topics t where not exists (select 1 from chunks c where c.topic_id = t.id)")
            conn.execute(
                "update documents set status = 'hata', note = null, error = 'Sunucu yeniden başladığı için işlem yarım kaldı.' "
                "where status in ('yukleniyor', 'okunuyor', 'konular')"
            )
            conn.execute("delete from jobs where created_at < now() - interval '7 days'")
            conn.execute(
                "delete from users where email like %s and created_at < now() - %s * interval '1 day'", (f"%@{GUEST_DOMAIN}", GUEST_DAYS)
            )
            push.reload(conn)
    except psycopg.OperationalError as e:
        print(f"Uyarı: veritabanına bağlanılamadı ({e}). Docker'daki veritabanı çalışıyor mu?")
    stop = threading.Event()
    push.start(stop)
    ahead.start(stop)
    yield
    stop.set()


app = FastAPI(title="Akıllı Ders Asistanı API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store(settings: Settings = Depends(get_settings)) -> PgStore:
    return PgStore(settings.database_url, settings.upload_dir)


@app.get("/health")
def health() -> dict:
    return {"durum": "çalışıyor"}


# --- Giriş ---------------------------------------------------------------


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=6, max_length=200)


def _session(user_id: str, email: str, settings: Settings, days: int | None = None) -> dict:
    token = create_token(user_id, email, settings.jwt_secret, days or settings.token_days)
    return {"token": token, "user": {"id": user_id, "email": email}}


@app.post("/auth/register")
def register(body: Credentials, conn: psycopg.Connection = Depends(get_conn), settings: Settings = Depends(get_settings)):
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Geçerli bir e-posta adresi girin.")
    try:
        row = conn.execute(
            "insert into users (email, password_hash) values (%s, %s) returning id",
            (email, hash_password(body.password)),
        ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Bu e-posta ile zaten bir hesap var. Giriş yapın.")
    return _session(str(row["id"]), email, settings)


@app.post("/auth/login")
def login(body: Credentials, conn: psycopg.Connection = Depends(get_conn), settings: Settings = Depends(get_settings)):
    email = body.email.strip().lower()
    row = conn.execute("select id, password_hash from users where email = %s", (email,)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "E-posta veya şifre hatalı.")
    return _session(str(row["id"]), email, settings)


@app.post("/auth/guest")
def guest(conn: psycopg.Connection = Depends(get_conn), settings: Settings = Depends(get_settings)):
    """Kayıt olmadan denemek için geçici hesap; şifresi yoktur, 7 gün sonra verileriyle silinir."""
    email = f"misafir-{uuid.uuid4().hex[:12]}@{GUEST_DOMAIN}"
    row = conn.execute("insert into users (email, password_hash) values (%s, '-') returning id", (email,)).fetchone()
    return _session(str(row["id"]), email, settings, GUEST_DAYS)


@app.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email}


# --- Dersler -------------------------------------------------------------


class NewCourse(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    exam_type: Literal["universite", "yks"] = "universite"


@app.get("/courses")
def list_courses(user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        "select c.id, c.name, c.exam_type, c.exam_date, c.created_at, count(d.id) as document_count "
        "from courses c left join documents d on d.course_id = c.id "
        "where c.user_id = %s group by c.id order by c.created_at desc",
        (user.id,),
    ).fetchall()


@app.post("/courses", status_code=201)
def create_course(body: NewCourse, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        "insert into courses (user_id, name, exam_type) values (%s, %s, %s) returning id, name, exam_type, created_at",
        (user.id, body.name.strip(), body.exam_type),
    ).fetchone()


def _own_course(conn: psycopg.Connection, course_id: str, user_id: str) -> dict:
    try:
        uuid.UUID(course_id)
    except ValueError:
        raise HTTPException(404, "Ders bulunamadı.")
    row = conn.execute(
        "select id, name, exam_type, exam_date, created_at from courses where id = %s and user_id = %s", (course_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Ders bulunamadı.")
    return row


@app.get("/courses/{course_id}")
def get_course(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    course = _own_course(conn, course_id, user.id)
    documents = conn.execute(
        "select id, file_name, page_count, status, error, note, created_at from documents "
        "where course_id = %s order by created_at, id",
        (course_id,),
    ).fetchall()
    topics = conn.execute(
        "select t.id, t.title, t.position, (select c.document_id from chunks c where c.topic_id = t.id limit 1) as document_id "
        "from topics t where t.course_id = %s order by t.position",
        (course_id,),
    ).fetchall()
    return {**course, "documents": documents, "topics": topics}


# --- Dosya yükleme -------------------------------------------------------


def safe_name(name: str) -> str:
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name.translate(table))[-100:]


@app.post("/courses/{course_id}/documents", status_code=202)
def upload_document(
    course_id: str,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
    store: PgStore = Depends(get_store),
):
    _own_course(conn, course_id, user.id)
    limit = settings.max_upload_mb * 1024 * 1024
    name = file.filename or "dosya"
    if not name.lower().endswith((".pdf", ".pptx")):
        raise HTTPException(400, "Yalnızca PDF ve PPTX dosyaları yüklenebilir.")
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Dosya {settings.max_upload_mb} MB sınırını aşıyor.")
    charge_ai(conn, user.id)

    rel = f"{user.id}/{course_id}/{uuid.uuid4().hex[:8]}-{safe_name(name)}"
    path = settings.upload_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    row = conn.execute(
        "insert into documents (course_id, user_id, file_name, storage_path) values (%s, %s, %s, %s) "
        "returning id, file_name, page_count, status, error, note, created_at",
        (course_id, user.id, name, rel),
    ).fetchone()
    conn.execute("insert into files (document_id, data) values (%s, %s)", (row["id"], data))
    doc = DocumentRow(str(row["id"]), course_id, user.id, name, rel)
    background.add_task(process_document, doc, store, get_embedder(), extract_topics)
    return row


@app.post("/documents/{doc_id}/retry", status_code=202)
def retry_document(
    doc_id: str,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    store: PgStore = Depends(get_store),
):
    """Hata veren dosyayı yeniden yüklemeden tekrar işler."""
    row = conn.execute(
        "update documents set status = 'yukleniyor', error = null, note = null where id::text = %s and user_id = %s and status = 'hata' "
        "returning id, course_id, file_name, storage_path",
        (doc_id, user.id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Yeniden denenecek dosya bulunamadı.")
    charge_ai(conn, user.id)
    doc = DocumentRow(str(row["id"]), str(row["course_id"]), user.id, row["file_name"], row["storage_path"])
    background.add_task(process_document, doc, store, get_embedder(), extract_topics)
    return {"started": True}


# --- Kaynaklı soru cevap -------------------------------------------------


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default=[], max_length=10)


@app.post("/courses/{course_id}/ask", response_model=Answer)
def ask(course_id: str, body: Question, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    course = _own_course(conn, course_id, user.id)
    charge_chat(conn, user.id)
    question = body.question.strip()
    # "Peki bunun farkı ne?" gibi devam sorularında arama önceki soruyu da görsün.
    text = f"{body.history[-1].question} {question}" if body.history else question
    [vec] = get_embedder().embed([text])
    hits = search(conn, course_id, user.id, text, vec)
    try:
        return answer(question, hits, course["name"], body.history)
    except LLMError as e:
        raise HTTPException(503, str(e))


# --- Kaynak görüntüleyici ------------------------------------------------


@app.get("/documents/{doc_id}/pages/{page}")
def document_page(
    doc_id: str,
    page: int,
    quote: str | None = None,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    try:
        uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(404, "Dosya bulunamadı.")
    doc = conn.execute(
        "select id, file_name, storage_path, course_id from documents where id = %s and user_id = %s", (doc_id, user.id)
    ).fetchone()
    if doc is None:
        raise HTTPException(404, "Dosya bulunamadı.")
    try:
        data = read_file(conn, settings.upload_dir, doc["storage_path"])
    except FileNotFoundError:
        raise HTTPException(404, "Dosyanın aslı bulunamadı. Dosyayı silip yeniden yükleyin.")
    ocr = conn.execute(
        "select coalesce(bool_or(ocr), false) as ocr from chunks where document_id = %s and page = %s", (doc_id, page)
    ).fetchone()["ocr"]
    try:
        view = render_page(data, doc["file_name"], page, quote, ocr=ocr)
    except IndexError:
        raise HTTPException(404, "Sayfa bulunamadı.")
    return {"document_id": doc_id, "course_id": str(doc["course_id"]), "file_name": doc["file_name"], **view.__dict__}


# --- Çoktan seçmeli test -------------------------------------------------


class NewQuiz(BaseModel):
    count: Literal[5, 10, 20] = 10
    mode: Literal["sinav", "calisma"] = "calisma"
    topic_ids: list[str] | None = None
    focus_weak: bool = False  # Soruların yarısı zayıf konulardan gelir.
    difficulty: Literal["karisik", "kolay", "orta", "zor"] = "karisik"


class AnswerBody(BaseModel):
    chosen_index: int = Field(ge=0, le=4)


QUESTION_COLS = (
    "q.id, q.position, q.stem, q.options, q.correct_index, q.explanation, q.chosen_index, q.flagged, q.difficulty, q.hint, q.hint_used, "
    "q.topic_id, t.title as topic_title, c.page, c.document_id, d.file_name"
)
QUESTION_FROM = (
    "from questions q left join topics t on t.id = q.topic_id "
    "left join chunks c on c.id = q.chunk_id left join documents d on d.id = c.document_id"
)


def _question_view(row: dict, reveal: bool) -> dict:
    out = {
        "id": str(row["id"]),
        "position": row["position"],
        "stem": row["stem"],
        "options": row["options"],
        "chosen_index": row["chosen_index"],
        "flagged": row["flagged"],
        "difficulty": row["difficulty"],
        "has_hint": bool(row["hint"]),
        "hint_used": row["hint_used"],
        "hint": row["hint"] if row["hint_used"] or reveal else None,
        "topic_id": str(row["topic_id"]) if row["topic_id"] else None,
        "topic_title": row["topic_title"],
    }
    if reveal:
        out["correct_index"] = row["correct_index"]
        out["explanation"] = row["explanation"]
        out["source"] = (
            {"document_id": str(row["document_id"]), "file_name": row["file_name"], "page": row["page"]}
            if row["document_id"]
            else None
        )
    return out


def _own_quiz(conn: psycopg.Connection, quiz_id: str, user_id: str) -> dict:
    try:
        uuid.UUID(quiz_id)
    except ValueError:
        raise HTTPException(404, "Test bulunamadı.")
    row = conn.execute(
        "select z.id, z.course_id, z.mode, z.purpose, z.day_id, z.created_at, z.finished_at, c.name as course_name, c.exam_type "
        "from quizzes z join courses c on c.id = z.course_id where z.id = %s and z.user_id = %s",
        (quiz_id, user_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Test bulunamadı.")
    return row


def _score(questions: list[dict]) -> dict:
    counted = [q for q in questions if not q["flagged"]]
    correct = sum(1 for q in counted if q["chosen_index"] == q["correct_index"])
    blank = sum(1 for q in counted if q["chosen_index"] is None)
    return {"correct": correct, "wrong": len(counted) - correct - blank, "blank": blank, "total": len(counted)}


def _quiz_view(conn: psycopg.Connection, quiz: dict) -> dict:
    rows = conn.execute(f"select {QUESTION_COLS} {QUESTION_FROM} where q.quiz_id = %s order by q.position", (quiz["id"],)).fetchall()
    finished = quiz["finished_at"] is not None
    questions = []
    for r in rows:
        # Çalışma modunda cevaplanan sorunun cevabı hemen görünür; sınav modunda test bitince.
        reveal = finished or (quiz["mode"] == "calisma" and r["chosen_index"] is not None) or r["flagged"]
        questions.append(_question_view(r, reveal))
    view = {
        "id": str(quiz["id"]),
        "course_id": str(quiz["course_id"]),
        "course_name": quiz["course_name"],
        "exam_type": quiz["exam_type"],
        "mode": quiz["mode"],
        "purpose": quiz["purpose"],
        "day_id": str(quiz["day_id"]) if quiz["day_id"] else None,
        "created_at": quiz["created_at"],
        "finished_at": quiz["finished_at"],
        "questions": questions,
    }
    if finished:
        view["score"] = _score(rows)
    return view


def create_quiz(course_id: str, body: NewQuiz, user: User, conn: psycopg.Connection) -> dict:
    """Testi soru bankasından kurar; bankada yetmeyen kadarı için soru üretir."""
    course = _own_course(conn, course_id, user.id)
    topic_ids = None
    if body.topic_ids:
        try:
            topic_ids = [str(uuid.UUID(t)) for t in body.topic_ids]
        except ValueError:
            raise HTTPException(400, "Geçersiz konu seçimi.")
    parts = [(topic_ids, body.count)]
    if body.focus_weak:
        weak = [t["id"] for t in _topic_progress(conn, course_id, user.id) if t["level"] == "zayif"]
        if topic_ids:
            weak = [t for t in weak if t in topic_ids]
        if not weak:
            raise HTTPException(400, "Henüz zayıf konun yok. Önce birkaç test çöz; başarısı %60'ın altındaki konular zayıf sayılır.")
        parts = [(weak, (body.count + 1) // 2), (topic_ids, body.count // 2)]
    questions: list[dict] = []
    try:
        for ids, count in parts:
            bank.ensure(conn, course, user.id, ids, body.difficulty, count)
            questions += bank.draw(conn, course_id, ids, body.difficulty, count)
    except LLMError as e:
        if not questions:
            raise HTTPException(503, str(e))
    questions.sort(key=lambda q: bank.ORDER.get(q["difficulty"], 1))
    quiz_id = bank.create_quiz(conn, course_id, user.id, questions, mode=body.mode)
    return _quiz_view(conn, _own_quiz(conn, quiz_id, user.id))


@app.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    return _quiz_view(conn, _own_quiz(conn, quiz_id, user.id))


@app.get("/courses/{course_id}/quizzes")
def list_quizzes(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    return conn.execute(
        "select z.id, z.mode, z.purpose, z.created_at, z.finished_at, count(q.id) as total, "
        "count(q.id) filter (where not q.flagged and q.chosen_index = q.correct_index) as correct "
        "from quizzes z left join questions q on q.quiz_id = z.id "
        "where z.course_id = %s and z.user_id = %s and (z.purpose = 'serbest' or z.finished_at is not null "
        # Önceden hazırlanmış ama başlanmamış gün testleri geçmişte görünmez.
        "or exists (select 1 from questions a where a.quiz_id = z.id and a.answered_at is not null)) group by z.id order by z.created_at desc limit 50",
        (course_id, user.id),
    ).fetchall()


def _own_question(conn: psycopg.Connection, quiz: dict, question_id: str) -> dict:
    try:
        uuid.UUID(question_id)
    except ValueError:
        raise HTTPException(404, "Soru bulunamadı.")
    row = conn.execute(
        f"select {QUESTION_COLS} {QUESTION_FROM} where q.id = %s and q.quiz_id = %s", (question_id, quiz["id"])
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Soru bulunamadı.")
    return row


@app.post("/quizzes/{quiz_id}/questions/{question_id}/answer")
def answer_question(
    quiz_id: str, question_id: str, body: AnswerBody,
    user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn),
):
    quiz = _own_quiz(conn, quiz_id, user.id)
    if quiz["finished_at"] is not None:
        raise HTTPException(409, "Bu test bitti; cevaplar değiştirilemez.")
    row = _own_question(conn, quiz, question_id)
    if body.chosen_index >= len(row["options"]):
        raise HTTPException(400, "Geçersiz şık.")
    if quiz["mode"] == "calisma" and row["chosen_index"] is not None:
        raise HTTPException(409, "Bu soruyu zaten cevapladınız.")
    conn.execute("update questions set chosen_index = %s, answered_at = now() where id = %s", (body.chosen_index, row["id"]))
    if quiz["mode"] == "calisma" and body.chosen_index != row["correct_index"] and not row["flagged"]:
        cards_mod.bring_forward(conn, user.id, [str(row["topic_id"]) if row["topic_id"] else None])
    row = {**row, "chosen_index": body.chosen_index}
    return _question_view(row, reveal=quiz["mode"] == "calisma" or row["flagged"])


@app.post("/quizzes/{quiz_id}/questions/{question_id}/hint")
def use_hint(quiz_id: str, question_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    """İpucunu açar; ipucu alınan sorunun konusu ertesi günün tekrarına girer."""
    quiz = _own_quiz(conn, quiz_id, user.id)
    row = _own_question(conn, quiz, question_id)
    if quiz["mode"] != "calisma" or quiz["finished_at"] is not None or not row["hint"]:
        raise HTTPException(409, "Bu soruda ipucu kullanılamaz.")
    if row["chosen_index"] is None:
        conn.execute("update questions set hint_used = true where id = %s", (row["id"],))
        row = {**row, "hint_used": True}
    return _question_view(row, reveal=row["chosen_index"] is not None)


@app.post("/quizzes/{quiz_id}/questions/{question_id}/flag")
def flag_question(quiz_id: str, question_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    quiz = _own_quiz(conn, quiz_id, user.id)
    row = _own_question(conn, quiz, question_id)
    conn.execute("update questions set flagged = true where id = %s", (row["id"],))
    return _question_view({**row, "flagged": True}, reveal=True)


@app.post("/quizzes/{quiz_id}/finish")
def finish_quiz(quiz_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    quiz = _own_quiz(conn, quiz_id, user.id)
    if quiz["finished_at"] is None:
        if quiz["purpose"] != "serbest" and conn.execute(
            "select 1 from questions where quiz_id = %s and chosen_index is null and not flagged limit 1", (quiz["id"],)
        ).fetchone():
            raise HTTPException(409, "Günü tamamlamak için testteki bütün soruları cevapla.")
        conn.execute("update quizzes set finished_at = now() where id = %s", (quiz["id"],))
        if quiz["mode"] == "sinav":
            wrong = conn.execute(
                "select distinct topic_id from questions where quiz_id = %s and not flagged "
                "and chosen_index is not null and chosen_index <> correct_index and topic_id is not null",
                (quiz["id"],),
            ).fetchall()
            cards_mod.bring_forward(conn, user.id, [str(r["topic_id"]) for r in wrong])
        if quiz["purpose"] == "tekrar":
            daily.finish_review(conn, str(quiz["id"]))
        elif quiz["purpose"] == "gun":
            routes2.complete_day(conn, str(quiz["course_id"]), str(quiz["day_id"]))
            ahead.kick(str(quiz["course_id"]))
    return _quiz_view(conn, _own_quiz(conn, quiz_id, user.id))


# --- Yanlış takibi -------------------------------------------------------


def level(correct: int, answered: int) -> str | None:
    """Son 10 cevaba göre: %60 altı zayıf, %60-80 orta, %80 üstü iyi."""
    if answered == 0:
        return None
    pct = 100 * correct / answered
    return "zayif" if pct < 60 else "orta" if pct <= 80 else "iyi"


def _topic_progress(conn: psycopg.Connection, course_id: str, user_id: str) -> list[dict]:
    rows = conn.execute(
        "select t.id, t.title, t.position, coalesce(a.correct, 0) as correct, coalesce(a.answered, 0) as answered, "
        "count(f.id) as cards, count(f.id) filter (where f.known_streak >= %(learned)s) as learned, "
        "count(f.id) filter (where f.known_streak < %(learned)s and f.due_at <= now()) as due "
        "from topics t left join topic_accuracy a on a.topic_id = t.id and a.user_id = t.user_id "
        "left join flashcards f on f.topic_id = t.id "
        "where t.course_id = %(course)s and t.user_id = %(user)s "
        "group by t.id, a.correct, a.answered order by t.position",
        {"course": course_id, "user": user_id, "learned": cards_mod.LEARNED_STREAK},
    ).fetchall()
    return [
        {
            "id": str(r["id"]),
            "title": r["title"],
            "correct": r["correct"],
            "answered": r["answered"],
            "accuracy": round(100 * r["correct"] / r["answered"]) if r["answered"] else None,
            "level": level(r["correct"], r["answered"]),
            "cards": r["cards"],
            "learned": r["learned"],
            "due": r["due"],
        }
        for r in rows
    ]


@app.get("/courses/{course_id}/progress")
def course_progress(course_id: str, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    _own_course(conn, course_id, user.id)
    topics = _topic_progress(conn, course_id, user.id)
    order = {"zayif": 0, "orta": 1, "iyi": 2, None: 3}
    totals = conn.execute(
        "select count(*) as total, count(*) filter (where known_streak >= %(learned)s) as learned, "
        "count(*) filter (where known_streak < %(learned)s and due_at <= now()) as due "
        "from flashcards where course_id = %(course)s and user_id = %(user)s",
        {"course": course_id, "user": user.id, "learned": cards_mod.LEARNED_STREAK},
    ).fetchone()
    job = conn.execute(
        "select status, error from jobs where course_id = %s and kind = 'kart' order by created_at desc limit 1", (course_id,)
    ).fetchone()
    return {
        "topics": topics,
        "weak": [t for t in sorted(topics, key=lambda t: (order[t["level"]], t["accuracy"] or 0)) if t["level"] == "zayif"],
        "cards": {**totals, "running": bool(job and job["status"] == "suruyor"), "error": job["error"] if job else None},
    }


# --- Flashcard -----------------------------------------------------------


@app.get("/courses/{course_id}/flashcards/due")
def due_flashcards(
    course_id: str,
    topics: str | None = None,  # virgülle ayrılmış konu kimlikleri
    limit: int = 30,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
):
    _own_course(conn, course_id, user.id)
    params = {"course": course_id, "user": user.id, "learned": cards_mod.LEARNED_STREAK, "limit": max(1, min(limit, 100))}
    topic_filter = ""
    if topics:
        try:
            params["topics"] = [str(uuid.UUID(t)) for t in topics.split(",") if t]
        except ValueError:
            raise HTTPException(400, "Geçersiz konu.")
        topic_filter = "and f.topic_id = any(%(topics)s::uuid[])"
    rows = conn.execute(
        "select f.id, f.front, f.back, f.known_streak, f.topic_id, t.title as topic_title, c.page, c.document_id, d.file_name "
        "from flashcards f left join topics t on t.id = f.topic_id left join chunks c on c.id = f.chunk_id "
        "left join documents d on d.id = c.document_id "
        f"where f.course_id = %(course)s and f.user_id = %(user)s and f.known_streak < %(learned)s and f.due_at <= now() {topic_filter} "
        "order by f.due_at, t.position, f.id limit %(limit)s",
        params,
    ).fetchall()
    return [
        {
            "id": str(r["id"]),
            "front": r["front"],
            "back": r["back"],
            "known_streak": r["known_streak"],
            "topic_id": str(r["topic_id"]) if r["topic_id"] else None,
            "topic_title": r["topic_title"],
            "source": {"document_id": str(r["document_id"]), "file_name": r["file_name"], "page": r["page"]} if r["document_id"] else None,
        }
        for r in rows
    ]


class ReviewBody(BaseModel):
    known: bool
    reviewed_at: datetime | None = None  # çevrimdışı tekrarlar eşitlenirken cihazdaki zaman


@app.post("/flashcards/{card_id}/review")
def review_flashcard(card_id: str, body: ReviewBody, user: User = Depends(get_current_user), conn: psycopg.Connection = Depends(get_conn)):
    try:
        uuid.UUID(card_id)
    except ValueError:
        raise HTTPException(404, "Kart bulunamadı.")
    at = body.reviewed_at
    if at is not None:
        now = datetime.now(timezone.utc)
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if at > now or at < now - timedelta(days=30):
            at = None  # bozuk saatli cihazlar için şimdiyi kullan
    row = cards_mod.review(conn, card_id, user.id, body.known, at)
    if row is None:
        raise HTTPException(404, "Kart bulunamadı.")
    return {**row, "id": str(row["id"])}


# --- Silme ---------------------------------------------------------------


@app.delete("/documents/{doc_id}")
def delete_document(
    doc_id: str,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    try:
        uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(404, "Dosya bulunamadı.")
    doc = conn.execute(
        "select id, course_id, storage_path, status from documents where id = %s and user_id = %s", (doc_id, user.id)
    ).fetchone()
    if doc is None:
        raise HTTPException(404, "Dosya bulunamadı.")
    if doc["status"] not in ("hazir", "hata"):
        raise HTTPException(409, "Dosya hâlâ işleniyor. Bitince silebilirsiniz.")
    with conn.transaction():
        topic_ids = [
            r["topic_id"]
            for r in conn.execute(
                "select distinct topic_id from chunks where document_id = %s and topic_id is not null", (doc_id,)
            ).fetchall()
        ]
        # Bu dosyadan üretilen kartlar silinir; çözülmüş test soruları geçmişte kalır.
        conn.execute("delete from flashcards where chunk_id in (select id from chunks where document_id = %s)", (doc_id,))
        conn.execute("delete from documents where id = %s", (doc_id,))
        conn.execute("delete from course_summaries where course_id = %s and document_ids ? %s", (doc["course_id"], doc_id))
        # Başka dosyada içeriği kalmayan konular da kaldırılır.
        conn.execute(
            "delete from topics t where t.id = any(%s) and not exists (select 1 from chunks c where c.topic_id = t.id)",
            (topic_ids,),
        )
    (settings.upload_dir / doc["storage_path"]).unlink(missing_ok=True)
    return {"deleted": True}


@app.delete("/courses/{course_id}")
def delete_course(
    course_id: str,
    user: User = Depends(get_current_user),
    conn: psycopg.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    _own_course(conn, course_id, user.id)
    paths = [r["storage_path"] for r in conn.execute("select storage_path from documents where course_id = %s", (course_id,)).fetchall()]
    conn.execute("delete from courses where id = %s", (course_id,))
    for p in paths:
        (settings.upload_dir / p).unlink(missing_ok=True)
    return {"deleted": True}


from . import jobs, routes2  # noqa: E402  (yardımcılar yukarıda tanımlandıktan sonra)

app.include_router(routes2.router)
app.include_router(jobs.router)
app.include_router(push.router)


# --- Web uygulaması --------------------------------------------------------
# app/dist varsa tek adresten hem uygulama hem API yayınlanır.


@app.get("/{path:path}", include_in_schema=False)
def web(path: str, settings: Settings = Depends(get_settings)):
    root = settings.web_dir.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise HTTPException(404, "Bulunamadı.")
    target = (root / path).resolve()
    if path and target.is_relative_to(root) and target.is_file():
        # Adında özet (hash) olan dosyalar değişmez; tarayıcı saklayabilir.
        cache = "public, max-age=31536000, immutable" if path.startswith(("_expo/", "assets/")) else "no-cache"
        return FileResponse(target, headers={"Cache-Control": cache})
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
