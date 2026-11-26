from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .auth import User, get_current_user
from .config import Settings, get_settings
from .db import get_client
from .embeddings import get_embedder
from .ingest import process_document
from .supabase_store import SupabaseStore
from .topics import extract_topics

app = FastAPI(title="Akıllı Ders Asistanı API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store(settings: Settings = Depends(get_settings)) -> SupabaseStore:
    return SupabaseStore(get_client(settings))


@app.get("/health")
def health() -> dict:
    return {"durum": "çalışıyor"}


@app.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email}


@app.post("/documents/{doc_id}/process", status_code=202)
def process(
    doc_id: str,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    store: SupabaseStore = Depends(get_store),
) -> dict:
    """Uygulama dosyayı depoya yükleyip documents satırını ekledikten sonra bunu çağırır."""
    doc = store.get_document(doc_id, user.id)
    if doc is None:
        raise HTTPException(404, "Dosya bulunamadı.")
    background.add_task(process_document, doc, store, get_embedder(), extract_topics)
    return {"durum": "isleniyor"}
