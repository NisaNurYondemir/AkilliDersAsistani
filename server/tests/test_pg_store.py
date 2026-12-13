from app.db import connect
from app.ingest import DocumentRow
from app.pg_store import PgStore


def test_chunks_are_searchable_by_vector(db_url, tmp_path):
    with connect(db_url) as c:
        uid = c.execute("insert into users (email, password_hash) values ('x@y.z', 'h') returning id").fetchone()["id"]
        cid = c.execute("insert into courses (user_id, name) values (%s, 'D') returning id", (uid,)).fetchone()["id"]
        did = c.execute(
            "insert into documents (course_id, user_id, file_name, storage_path) values (%s, %s, 'a.pdf', 'a') returning id",
            (cid, uid),
        ).fetchone()["id"]
    store = PgStore(db_url, tmp_path)
    doc = DocumentRow(str(did), str(cid), str(uid), "a.pdf", "a")
    [tid] = store.insert_topics(doc, ["Konu"], store.next_topic_position(str(cid)))
    near, far = [1.0] + [0.0] * 767, [0.0, 1.0] + [0.0] * 766
    store.insert_chunks([
        {"document_id": doc.id, "course_id": doc.course_id, "user_id": doc.user_id, "topic_id": tid, "page": 4, "content": "yakın", "embedding": near},
        {"document_id": doc.id, "course_id": doc.course_id, "user_id": doc.user_id, "topic_id": None, "page": 9, "content": "uzak", "embedding": far},
    ])
    store.set_status(doc.id, "hazir", page_count=10)
    import numpy as np

    with connect(db_url) as c:
        top = c.execute(
            "select page, content from chunks where course_id = %s order by embedding <=> %s limit 1",
            (cid, np.asarray(near, dtype=np.float32)),
        ).fetchone()
        status = c.execute("select status, page_count from documents where id = %s", (did,)).fetchone()
    assert top == {"page": 4, "content": "yakın"}
    assert status == {"status": "hazir", "page_count": 10}
