"""ingest.Store arayüzünün Supabase ile gerçeklenmesi."""

from supabase import Client

from .ingest import DocumentRow

BUCKET = "ders-dosyalari"


class SupabaseStore:
    def __init__(self, client: Client) -> None:
        self.db = client

    def get_document(self, doc_id: str, user_id: str) -> DocumentRow | None:
        res = (
            self.db.table("documents")
            .select("id, course_id, user_id, file_name, storage_path")
            .eq("id", doc_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return DocumentRow(**res.data[0]) if res.data else None

    def download(self, storage_path: str) -> bytes:
        return self.db.storage.from_(BUCKET).download(storage_path)

    def set_status(self, doc_id, status, error=None, page_count=None):
        values: dict = {"status": status, "error": error}
        if page_count is not None:
            values["page_count"] = page_count
        self.db.table("documents").update(values).eq("id", doc_id).execute()

    def next_topic_position(self, course_id: str) -> int:
        res = (
            self.db.table("topics").select("position").eq("course_id", course_id)
            .order("position", desc=True).limit(1).execute()
        )
        return (res.data[0]["position"] + 1) if res.data else 0

    def insert_topics(self, doc, titles, start_position):
        if not titles:
            return []
        rows = [
            {"course_id": doc.course_id, "user_id": doc.user_id, "title": t, "position": start_position + i}
            for i, t in enumerate(titles)
        ]
        res = self.db.table("topics").insert(rows).execute()
        return [r["id"] for r in res.data]

    def insert_chunks(self, rows):
        self.db.table("chunks").insert(rows).execute()
