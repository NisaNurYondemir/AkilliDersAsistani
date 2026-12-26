"""Dosya özeti ve ders kavram haritası üretimi."""

import re

import psycopg
from pydantic import BaseModel, Field

from .llm import parse

DOC_BUDGET = 60_000   # özet için modele gönderilen en fazla karakter
MAP_PER_TOPIC = 2_500
MAX_NODES = 24
MAX_EDGES = 40

SUMMARY_SYSTEM = (
    "Sen alanında uzman, konuyu öğrenciye sadeleştirerek anlatan bir öğretmensin. Verilen sayfalardan önce bunun hangi "
    "ders olduğunu ve hangi konuların işlendiğini anla. Sonra sınava hazırlanan öğrenci için konu konu özet yaz.\n"
    "Her konuda iki alan vardır ve karıştırılmaz:\n"
    "- text: kaynağın bu konuda anlattığı. Cümleleri kopyalama; fikri, neden önemli olduğunu ve adımların mantığını kendi "
    "sözlerinle açıkla.\n"
    "- extra: kaynakta olmayan ama konuyu anlamayı kolaylaştıran kendi alan bilgin: somut bir örnek, benzetme, atlanmış ön "
    "bilgi ya da sınavda sık yapılan hata. Kaynakla çelişme; emin olmadığın bilgiyi yazma, ekleyecek bir şey yoksa boş bırak.\n"
    "key_points ve concepts yalnızca kaynağa dayanır ve doğru sayfa numarasını taşır. Türkçe ve sade yaz."
)

MAP_SYSTEM = (
    "Sen bir dersin konuları arasındaki ilişkileri kavram haritası olarak çıkaran bir eğitim asistanısın. "
    "Yalnızca verilen materyale dayan. Düğümler konular ve en önemli kavramlardır; kenarlar aralarındaki "
    "ilişkiyi kısa bir fiil ya da ifadeyle anlatır (ör. 'kullanır', 'özel durumudur', 'iyileştirir'). "
    "Etiketleri Türkçe ve kısa (en fazla 4 kelime) yaz."
)


class KeyPoint(BaseModel):
    text: str
    page: int


class Concept(BaseModel):
    name: str
    definition: str = Field(description="1-2 cümlelik tanım")
    page: int


class Section(BaseModel):
    title: str = Field(description="Konu başlığı")
    page: int = Field(description="Konunun başladığı sayfa")
    text: str = Field(description="Kaynağa göre konu anlatımı, 3-6 cümle")
    extra: str = Field(default="", description="Kaynakta olmayan genel bilgiyle ek açıklama, 1-3 cümle")


class DocSummary(BaseModel):
    course: str = Field(default="", description="Kaynağın ait olduğu ders ve ana konusu, ör. 'Yapay Zeka: arama algoritmaları'")
    summary: str = Field(description="Dosyanın 3-4 cümlelik genel özeti")
    sections: list[Section] = Field(default=[], description="İşlenen konular, sayfa sırasıyla")
    key_points: list[KeyPoint] = Field(description="5-10 önemli nokta")
    concepts: list[Concept] = Field(description="5-12 temel kavram")


class MapNode(BaseModel):
    id: str = Field(description="Kısa benzersiz kimlik, ör. k1")
    label: str
    kind: str = Field(description="'konu' ya da 'kavram'")
    topic: int | None = Field(default=None, description="Konu düğümüyse konunun numarası")


class MapEdge(BaseModel):
    source: str
    target: str
    label: str


class ConceptMap(BaseModel):
    nodes: list[MapNode]
    edges: list[MapEdge]


def _sample(rows: list[dict], budget: int) -> list[dict]:
    """Bütçeyi aşan dosyalarda sayfalara eşit yayılmış parçalar seçer."""
    total = sum(len(r["content"]) for r in rows)
    if total <= budget:
        return rows
    keep = max(1, int(len(rows) * budget / total))
    step = len(rows) / keep
    return [rows[int(i * step)] for i in range(keep)]


def summarize_document(conn: psycopg.Connection, doc_id: str, file_name: str, page_count: int) -> dict:
    rows = conn.execute(
        "select page, content from chunks where document_id = %s order by page, id", (doc_id,)
    ).fetchall()
    if not rows:
        raise ValueError("Bu dosyada özetlenecek metin yok.")
    body = "\n\n".join(f"[Sayfa {r['page']}]\n{r['content']}" for r in _sample(rows, DOC_BUDGET))
    result = parse(
        f"'{file_name}' dosyasının sayfaları:\n\n{body}\n\nBu dosyanın konu konu özetini, önemli noktalarını ve temel kavramlarını çıkar.",
        DocSummary,
        system=SUMMARY_SYSTEM,
        effort="high",
    )
    valid = range(1, (page_count or 10_000) + 1)
    seen: set[str] = set()
    concepts = []
    for c in result.concepts:
        key = c.name.strip().lower()
        if key and key not in seen and c.page in valid:
            seen.add(key)
            concepts.append({"name": c.name.strip(), "definition": c.definition.strip(), "page": c.page})
    return {
        "course": result.course.strip(),
        "summary": result.summary.strip(),
        "sections": [
            {"title": s.title.strip(), "page": s.page, "text": s.text.strip(), "extra": s.extra.strip()}
            for s in result.sections
            if s.text.strip() and s.page in valid
        ],
        "key_points": [{"text": k.text.strip(), "page": k.page} for k in result.key_points if k.text.strip() and k.page in valid][:12],
        "concepts": concepts[:15],
    }


def _slug(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def build_concept_map(conn: psycopg.Connection, course_id: str, user_id: str) -> dict:
    topics = conn.execute(
        "select id, title from topics t where course_id = %s and user_id = %s "
        "and exists (select 1 from chunks c where c.topic_id = t.id) order by position",
        (course_id, user_id),
    ).fetchall()
    if len(topics) < 2:
        raise ValueError("Kavram haritası için en az iki konu gerekir. Önce dosya yükleyin.")
    sections = []
    for i, t in enumerate(topics, start=1):
        chunks = conn.execute("select content from chunks where topic_id = %s order by page, id", (t["id"],)).fetchall()
        text, used = [], 0
        for c in chunks:
            if used >= MAP_PER_TOPIC:
                break
            text.append(c["content"][: MAP_PER_TOPIC - used])
            used += len(text[-1])
        sections.append(f"### Konu {i}: {t['title']}\n" + "\n".join(text))
    result = parse(
        "\n\n".join(sections)
        + f"\n\nBu dersin kavram haritasını çıkar: her konu için bir 'konu' düğümü (topic alanına konu numarasını yaz), "
        f"konuların en önemli 1-2 kavramı için 'kavram' düğümleri ve aralarındaki ilişkiler. En fazla {MAX_NODES} düğüm.",
        ConceptMap,
        system=MAP_SYSTEM,
        effort="medium",
    )
    return clean_map(result, [(str(t["id"]), t["title"]) for t in topics])


def clean_map(result: ConceptMap, topics: list[tuple[str, str]]) -> dict:
    """Konu düğümlerini gerçek konulara bağlar, geçersiz ve tekrarlanan düğüm/kenarları atar."""
    nodes: list[dict] = []
    ids: dict[str, str] = {}  # modelin kimliği -> bizim kimliğimiz
    labels: set[str] = set()
    for i, (tid, title) in enumerate(topics, start=1):
        nodes.append({"id": f"t{i}", "label": title, "kind": "konu", "topic_id": tid})
        labels.add(_slug(title))
    for n in result.nodes:
        if n.kind == "konu" and n.topic and 1 <= n.topic <= len(topics):
            ids[n.id] = f"t{n.topic}"
            continue
        label = n.label.strip()
        if not label or _slug(label) in labels or len(nodes) >= MAX_NODES:
            # Aynı adlı düğüm varsa ona bağla.
            match = next((x["id"] for x in nodes if _slug(x["label"]) == _slug(label)), None)
            if match:
                ids[n.id] = match
            continue
        new_id = f"c{len(nodes) + 1}"
        nodes.append({"id": new_id, "label": label, "kind": "kavram", "topic_id": None})
        labels.add(_slug(label))
        ids[n.id] = new_id
    edges, seen = [], set()
    for e in result.edges:
        a, b = ids.get(e.source), ids.get(e.target)
        if not a or not b or a == b or (a, b) in seen or len(edges) >= MAX_EDGES:
            continue
        seen.add((a, b))
        edges.append({"source": a, "target": b, "label": e.label.strip()[:40]})
    return {"nodes": nodes, "edges": edges}
