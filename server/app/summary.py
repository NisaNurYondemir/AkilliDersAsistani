"""Kaynak özeti ve ders kavram haritası üretimi."""

import re

import psycopg
from pydantic import BaseModel, Field

from .llm import parse

TEXT_BUDGET = 120_000  # modele gönderilen en fazla karakter
MAX_GROUPS = 7
MAX_LINKS = 20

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
    "Sen bir dersin yapısını öğrenciye tek bakışta gösteren kavram haritası hazırlayan bir eğitim asistanısın. "
    "Konuları anlamca yakın birkaç ana başlıkta toplarsın, her konunun en önemli kavramlarını ve konular arasındaki "
    "gerçekten önemli ilişkileri yazarsın. Yalnızca verilen materyale dayan. Türkçe ve kısa yaz; ç, ğ, ı, İ, ö, ş, ü harflerini "
    "doğru kullan ('Ogrenme' değil 'Öğrenme')."
)

LENGTHS = {
    "kisa": "Kısa özet: her bölümün text alanı 1-2 cümle, extra yalnız çok gerekliyse; en fazla 6 önemli nokta ve 6 kavram.",
    "orta": "Orta uzunlukta özet: her bölümün text alanı 3-6 cümle, extra 1-3 cümle; 5-10 önemli nokta ve 5-12 kavram.",
    "uzun": "Ayrıntılı özet: her bölümün text alanı 8-12 cümle, adımlar ve koşullarla; extra bir örnek içersin; 10-15 önemli nokta ve 10-18 kavram.",
}


class KeyPoint(BaseModel):
    text: str
    source: int = Field(default=1, description="Kaynak numarası")
    page: int


class Concept(BaseModel):
    name: str
    definition: str = Field(description="1-2 cümlelik tanım")
    source: int = Field(default=1, description="Kaynak numarası")
    page: int


class Section(BaseModel):
    title: str = Field(description="Konu başlığı")
    source: int = Field(default=1, description="Kaynak numarası")
    page: int = Field(description="Konunun başladığı sayfa")
    text: str = Field(description="Kaynağa göre konu anlatımı")
    extra: str = Field(default="", description="Kaynakta olmayan genel bilgiyle ek açıklama")


class DocSummary(BaseModel):
    course: str = Field(default="", description="Kaynağın ait olduğu ders ve ana konusu, ör. 'Yapay Zeka: arama algoritmaları'")
    summary: str = Field(description="Kaynakların 3-4 cümlelik genel özeti")
    sections: list[Section] = Field(default=[], description="İşlenen konular, anlatım sırasıyla")
    key_points: list[KeyPoint] = Field(description="Önemli noktalar")
    concepts: list[Concept] = Field(description="Temel kavramlar")


class MapTopic(BaseModel):
    topic: int = Field(description="Konu numarası")
    concepts: list[str] = Field(default=[], description="Konunun en önemli 2-4 kavramı, her biri en fazla 4 kelime")


class MapGroup(BaseModel):
    title: str = Field(description="Ana başlık, en fazla 4 kelime")
    topics: list[MapTopic]


class MapLink(BaseModel):
    source: int = Field(description="Konu numarası")
    target: int = Field(description="Konu numarası")
    label: str = Field(description="İlişki: 'kullanır', 'özel durumudur' gibi, en fazla 4 kelime")


class ConceptMap(BaseModel):
    groups: list[MapGroup]
    links: list[MapLink] = []


def _sample(rows: list[dict], budget: int) -> list[dict]:
    """Bütçeyi aşan dosyalarda sayfalara eşit yayılmış parçalar seçer."""
    total = sum(len(r["content"]) for r in rows)
    if total <= budget:
        return rows
    keep = max(1, int(len(rows) * budget / total))
    step = len(rows) / keep
    return [rows[int(i * step)] for i in range(keep)]


def summarize(conn: psycopg.Connection, docs: list[dict], length: str = "orta") -> dict:
    """Bir ya da daha çok kaynağın tek özeti. docs: {"id", "file_name", "page_count"}."""
    parts = []
    for i, d in enumerate(docs, start=1):
        rows = conn.execute("select page, content from chunks where document_id = %s order by page, id", (d["id"],)).fetchall()
        body = "\n\n".join(f"[Sayfa {r['page']}]\n{r['content']}" for r in _sample(rows, TEXT_BUDGET // len(docs)))
        if body:
            parts.append(f"### Kaynak {i}: {d['file_name']}\n\n{body}")
    if not parts:
        raise ValueError("Bu kaynaklarda özetlenecek metin yok.")
    many = (
        " Kaynakları ayrı ayrı değil, tek bir bütün olarak özetle: aynı konu birden çok kaynakta geçiyorsa tek bölümde birleştir. "
        "Her bölümde, noktada ve kavramda dayandığı kaynağın numarasını (source) ve sayfasını yaz."
        if len(parts) > 1
        else ""
    )
    result = parse(
        "\n\n".join(parts) + f"\n\nKonu konu özeti, önemli noktaları ve temel kavramları çıkar.{many}\n{LENGTHS[length]}",
        DocSummary,
        system=SUMMARY_SYSTEM,
        effort="high",
    )

    def ref(source: int, page: int) -> dict | None:
        if not 1 <= source <= len(docs) or not 1 <= page <= (docs[source - 1]["page_count"] or 10_000):
            return None
        return {"document_id": str(docs[source - 1]["id"]), "page": page}

    seen: set[str] = set()
    concepts = []
    for c in result.concepts:
        key = c.name.strip().lower()
        if key and key not in seen and (r := ref(c.source, c.page)):
            seen.add(key)
            concepts.append({"name": c.name.strip(), "definition": c.definition.strip(), **r})
    return {
        "course": result.course.strip(),
        "summary": result.summary.strip(),
        "sections": [
            {"title": s.title.strip(), "text": s.text.strip(), "extra": s.extra.strip(), **r}
            for s in result.sections
            if s.text.strip() and (r := ref(s.source, s.page))
        ],
        "key_points": [{"text": k.text.strip(), **r} for k in result.key_points if k.text.strip() and (r := ref(k.source, k.page))][:16],
        "concepts": concepts[:20],
    }


def build_concept_map(conn: psycopg.Connection, course_id: str, user_id: str, topic_ids: list[str] | None = None) -> dict:
    topics = conn.execute(
        "select id::text as id, title from topics t where course_id = %s and user_id = %s and (%s::uuid[] is null or id = any(%s::uuid[])) "
        "and exists (select 1 from chunks c where c.topic_id = t.id) order by position",
        (course_id, user_id, topic_ids, topic_ids),
    ).fetchall()
    if len(topics) < 2:
        raise ValueError("Kavram haritası için en az iki konu gerekir.")
    per_topic = min(2_500, TEXT_BUDGET // len(topics))
    sections = []
    for i, t in enumerate(topics, start=1):
        row = conn.execute("select string_agg(content, E'\\n' order by page, id) as text from chunks where topic_id = %s", (t["id"],)).fetchone()
        sections.append(f"### Konu {i}: {t['title']}\n{(row['text'] or '')[:per_topic]}")
    result = parse(
        "\n\n".join(sections)
        + f"\n\nBu {len(topics)} konuyu 3 ile {MAX_GROUPS} arası ana başlıkta topla; her konu tam olarak bir başlıkta olsun. "
        f"Farklı konular arasındaki en önemli ilişkileri de yaz (en fazla {MAX_LINKS}).",
        ConceptMap,
        system=MAP_SYSTEM,
        effort="low",
    )
    source = conn.execute(
        "select string_agg(content, ' ') as text from chunks where topic_id = any(%s::uuid[])", ([t["id"] for t in topics],)
    ).fetchone()["text"]
    return fix_turkish(clean_map(result, topics), f"{source or ''} {' '.join(t['title'] for t in topics)}")


_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


# Kaynakta kelimenin kendisi değil de kökü geçiyorsa yalnız bu bilinen ekler tamamlanır ("training" gibi kelimelere dokunulmaz).
_SUFFIX = re.compile(r"(?:l[ae]r)?(?:[iu]|[sny]i|n?in|[sl]?[iu]n[iae]|[ndt][ae]|n?[iu]r|[iu]l[iu]r|l[iu]k|s[iu]z)?")


# Bağlantı yazılarında sık geçen, ders kaynağında bulunmayabilecek kelimeler.
_COMMON = "uygulanır kullanılır sağlar içerir değerlendirilir karşılaştırılır iyileştirir geliştirir dayanır çözer önler ölçer özel türü örneği aracı"


def _suffix(stem: str, suffix: str) -> str:
    """Harfsiz yazılmış eki ünlü uyumuna göre düzeltir: algoritma + lari -> ları, sezgisel + lik -> lik."""
    last = next((c for c in reversed(stem) if c in "aeıioöuü"), "e")
    out = ""
    for c in suffix:
        if c in "iu":
            c = {"a": "ı", "ı": "ı", "o": "u", "u": "u", "e": "i", "i": "i", "ö": "ü", "ü": "ü"}[last]
        if c in "aeıioöuü":
            last = c
        out += c
    return out


def fix_turkish(content: dict, source: str) -> dict:
    """Model bazen "Ogrenme" gibi Türkçe harfsiz yazar; kelimenin doğru yazımı ders kaynağından bulunur."""
    words: dict[str, str] = {}
    for w in re.findall(r"[^\W\d_]{3,}", f"{source} {_COMMON}"):
        w = _lower(w)
        key = w.translate(_FOLD)
        # Kaynakta harfsiz hâli de geçen kelime ("on" / "ön" gibi) belirsizdir, ona dokunulmaz.
        words[key] = w if words.get(key, w) == w else key

    def find(key: str) -> str | None:
        if key in words:
            return words[key]
        for n in range(len(key) - 1, 4, -1):  # kelime kaynakta başka bir ekle geçiyor olabilir
            stem = words.get(key[:n])
            # "optimali", "kontrolü" gibi uyuma girmeyen alıntı kelimeler bozulmasın
            if stem and _SUFFIX.fullmatch(key[n:]) and not re.search(r"[aou]l$", stem):
                return stem + _suffix(stem, key[n:])
        return None

    def fix_word(m: re.Match) -> str:
        w = m[0]
        low = w.lower() if w.isascii() else _lower(w)
        good = find(low.translate(_FOLD))
        # Modelin doğru yazdığı Türkçe harf geri alınmaz: yalnız harfsiz kalan yerler tamamlanır.
        if good is None or good == low or any(a != b and not a.isascii() for a, b in zip(low, good)):
            return w
        if w.isupper():
            return good.replace("i", "İ").replace("ı", "I").upper()
        return ("İ" if good[0] == "i" else good[0].upper()) + good[1:] if w[0].isupper() else good

    def fix(text: str) -> str:
        return re.sub(r"[^\W\d_]{3,}", fix_word, text)

    for g in content["groups"]:
        g["title"] = fix(g["title"])
        for t in g["topics"]:
            t["concepts"] = list(dict.fromkeys(fix(c) for c in t["concepts"]))
    for link in content["links"]:
        link["label"] = fix(link["label"])
    return content


def clean_map(result: ConceptMap, topics: list[dict]) -> dict:
    """Numaraları gerçek konulara bağlar; tekrarları atar, modelin unuttuğu konuları "Diğer konular" başlığına koyar."""
    groups: list[dict] = []
    placed: set[int] = set()

    def entry(n: int, concepts: list[str]) -> dict:
        return {"topic_id": topics[n - 1]["id"], "title": topics[n - 1]["title"], "concepts": concepts}

    for g in result.groups:
        items = []
        for t in g.topics:
            if 1 <= t.topic <= len(topics) and t.topic not in placed:
                placed.add(t.topic)
                items.append(entry(t.topic, list(dict.fromkeys(c.strip()[:60] for c in t.concepts if c.strip()))[:4]))
        if items:
            groups.append({"title": g.title.strip() or items[0]["title"], "topics": items})
    rest = [entry(n, []) for n in range(1, len(topics) + 1) if n not in placed]
    if rest:
        groups.append({"title": "Diğer konular", "topics": rest})
    links, seen = [], set()
    for e in result.links:
        pair = frozenset((e.source, e.target))
        if len(pair) == 2 and pair not in seen and all(1 <= n <= len(topics) for n in pair) and e.label.strip():
            seen.add(pair)
            links.append({"source": topics[e.source - 1]["id"], "target": topics[e.target - 1]["id"], "label": e.label.strip()[:60]})
    return {"groups": groups, "links": links[:MAX_LINKS]}


def upgrade_map(content: dict, topic_docs: dict[str, str]) -> dict:
    """Önceki sürümün düğüm/kenar haritasını yeni düzene çevirir: konular dosyalarına göre toplanır."""
    if "groups" in content:
        return content
    topics = {n["id"]: {"topic_id": n["topic_id"], "title": n["label"], "concepts": []} for n in content["nodes"] if n["kind"] == "konu" and n["topic_id"] in topic_docs}
    concepts = {n["id"]: n["label"] for n in content["nodes"] if n["kind"] != "konu"}
    links = []
    for e in content["edges"]:
        a, b = topics.get(e["source"]), topics.get(e["target"])
        if a and b:
            links.append({"source": a["topic_id"], "target": b["topic_id"], "label": e["label"]})
        elif (t := a or b) and (c := concepts.get(e["target"] if a else e["source"])) and c not in t["concepts"]:
            t["concepts"].append(c)
    groups: dict[str, dict] = {}
    for t in topics.values():
        name = topic_docs[t["topic_id"]]
        groups.setdefault(name, {"title": name.rsplit(".", 1)[0], "topics": []})["topics"].append(t)
    return {"groups": list(groups.values()), "links": links}
