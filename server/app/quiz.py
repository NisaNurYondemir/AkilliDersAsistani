"""Ders materyalinden çoktan seçmeli soru üretimi."""

import random
import re
from dataclasses import dataclass

import psycopg
from pydantic import BaseModel, Field

from .llm import parse

LETTERS = "ABCDE"


def option_count(exam_type: str) -> int:
    return 5 if exam_type == "yks" else 4


SYSTEM = (
    "Sen alanında uzman, ölçme değerlendirme bilen deneyimli bir öğretim elemanısın. Verilen ders alıntılarının "
    "KONUSUNU ölçen, Türkçe, çoktan seçmeli sınav soruları yazarsın.\n\n"
    "Nasıl çalışırsın: Alıntılar sana dersin hangi konuları hangi derinlikte işlediğini gösterir. Önce alıntıdaki sınavda "
    "sorulmaya değer kavramı, yöntemi ya da ilişkiyi belirle (concept). Sonra o kavramı anlayanla ezberleyeni ayıran bir "
    "soru yaz. Alıntıdaki cümleyi soruya çevirme. Örnek, senaryo, sayı ve veri üretmek için kendi alan bilgini kullan; "
    "ama soru dersin kapsamı içinde kalsın ve alıntıyla çelişmesin.\n\n"
    "Soru türlerini karıştır (kind):\n"
    "- uygulama: küçük bir senaryo, veri ya da örnek ver; kavramın orada nasıl işlediğini sor.\n"
    "- karsilastirma: iki yöntem ya da kavram arasındaki farkın bir durumda doğurduğu sonucu sor.\n"
    "- neden_sonuc: bir koşul değişirse ne olacağını ve nedenini sor.\n"
    "- hesaplama: konu sayısal ise kısa bir hesap yaptır; sonucu iki kez kontrol et.\n"
    "- hata_bulma: yaygın bir yanılgıyı ya da hatalı bir uygulamayı buldur.\n"
    "- kavram: tanımın kendisini değil, ayırt edici özelliğini sor. En fazla beş soruda bir.\n\n"
    "Kesinlikle yapma: cümleden kelime çıkarıp boşluk doldurtmak; \"X ne yapmıştır\", \"X kimdir\", \"aşağıdakilerden "
    "hangisi metinde geçer\" gibi ezber soruları; \"metne göre\", \"alıntıya göre\", \"slaytta\" demek (öğrenci metni "
    "görmüyor, soru tek başına anlaşılmalı); ders adı, hoca, kaynakça, tarih, sayfa düzeni gibi önemsiz ayrıntıları sormak; "
    "\"hepsi\", \"hiçbiri\" şıkları; şıkların başına harf yazmak.\n\n"
    "Şıklar: tek doğru cevap olsun. Çeldiriciler öğrencilerin gerçekten yaptığı hatalardan gelsin, aynı türde ve benzer "
    "uzunlukta olsun; doğru şık uzunluğuyla ya da kesin ifadesiyle belli olmasın. Açıklama: doğru cevabın nedenini ve en "
    "güçlü çeldiricinin neden yanlış olduğunu 2-3 cümlede anlat. Aynı kavramı iki kez sorma. İpucu (hint): "
    "doğru şıkkı söylemeden hangi özelliğe ya da adıma bakılacağını bir cümleyle hatırlat."
)

DIFFICULTY = {
    "kolay": "Kolay düzeyde: temel kavramların anlaşıldığını yoklayan, tek adımda çözülen sorular.",
    "orta": "Orta düzeyde: kavramı yeni bir duruma uygulamayı ya da iki kavramı ayırt etmeyi gerektiren sorular.",
    "zor": "Zor düzeyde: birden çok adım, birden çok kavramın birlikte kullanımı ya da ince ayrım gerektiren sorular.",
    "karisik": "Soruların üçte biri kolay, üçte biri orta, üçte biri zor olsun; her sorunun difficulty alanını doğru doldur.",
}

# Alıntıya gönderme yapan ya da boşluk doldurtan sorular modelden gelse bile elenir.
_BANNED = re.compile(
    r"\b(metne|alıntıya|slayta|sunuma|kaynağa|materyale) göre\b|\b(metinde|alıntıda|slaytta|slaytlarda|sunumda|materyalde) "
    r"(geçen|belirtilen|anlatılan|verilen|ifade)|_{2,}|\.{4,}|…{2,}|\bboşlu(k|ğ)\w* (uygun|doldur|getir|hangi)",
    re.I,
)


class GenQuestion(BaseModel):
    excerpt: int = Field(description="Sorunun dayandığı alıntı numarası")
    concept: str = Field(default="", description="Sorunun ölçtüğü kavram ve ne tür bir anlayışı yokladığı, bir cümle")
    kind: str = Field(default="", description="uygulama, karsilastirma, neden_sonuc, hesaplama, hata_bulma ya da kavram")
    stem: str = Field(description="Soru kökü; tek başına anlaşılır, gerekiyorsa senaryoyu içerir")
    options: list[str] = Field(description="Şıklar, harfsiz")
    correct_index: int = Field(description="Doğru şıkkın 0'dan başlayan sırası")
    explanation: str
    hint: str = Field(default="", description="Cevabı ele vermeden düşünmeye yön veren bir cümlelik ipucu")
    difficulty: str = Field(default="orta", description="kolay, orta ya da zor")


class GenQuiz(BaseModel):
    questions: list[GenQuestion]


@dataclass
class Excerpt:
    chunk_id: str
    topic_id: str | None
    page: int
    content: str


@dataclass
class QuizQuestion:
    chunk_id: str
    topic_id: str | None
    stem: str
    options: list[str]
    correct_index: int
    explanation: str
    hint: str = ""
    difficulty: str = "orta"


def pick_excerpts(conn: psycopg.Connection, course_id: str, user_id: str, topic_ids: list[str] | None, n: int) -> list[Excerpt]:
    """Konulara dengeli dağılmış, rastgele n parça seçer."""
    params: dict = {"course": course_id, "user": user_id, "n": n}
    topic_filter = ""
    if topic_ids:
        topic_filter = "and c.topic_id = any(%(topics)s::uuid[])"
        params["topics"] = topic_ids
    rows = conn.execute(
        f"""
        select id, topic_id, page, content from (
          select c.id, c.topic_id, c.page, c.content,
                 row_number() over (partition by c.topic_id order by random()) as rn
          from chunks c
          where c.course_id = %(course)s and c.user_id = %(user)s and length(c.content) > 40 {topic_filter}
        ) t order by rn, random() limit %(n)s
        """,
        params,
    ).fetchall()
    return [Excerpt(str(r["id"]), str(r["topic_id"]) if r["topic_id"] else None, r["page"], r["content"]) for r in rows]


def ask_text(count: int, exam_type: str, difficulty: str, avoid: list[str] | None = None) -> str:
    """Soru isteğinin alıntılardan bağımsız kısmı (günlük not isteği de bunu kullanır)."""
    style = "YKS (TYT/AYT) tarzında" if exam_type == "yks" else "üniversite ara sınav / final tarzında"
    old = "\n".join(f"- {s}" for s in avoid or [])
    return (
        (f"Öğrenciye daha önce sorulanlar (bunları ve çok benzerlerini sorma):\n{old}\n\n" if old else "")
        + f"Bu konulardan {style} {count} soru yaz. {DIFFICULTY.get(difficulty, DIFFICULTY['orta'])} "
        f"Soruları alıntılara olabildiğince eşit dağıt. Her soruda TAM OLARAK {option_count(exam_type)} şık olsun."
    )


def build_prompt(excerpts: list[Excerpt], count: int, exam_type: str, difficulty: str = "orta", avoid: list[str] | None = None) -> str:
    body = "\n\n".join(f"[{i}] (sayfa {e.page})\n{e.content}" for i, e in enumerate(excerpts, start=1))
    return f"Alıntılar:\n\n{body}\n\n" + ask_text(count, exam_type, difficulty, avoid)


_LETTER = re.compile(r"^\s*[A-Ea-e]\s*[\)\.:-]\s+")


def _strip_letter(option: str) -> str:
    return _LETTER.sub("", option.strip(), count=1).strip()


def validate(gen: GenQuiz, excerpts: list[Excerpt], n_options: int, rng: random.Random) -> list[QuizQuestion]:
    out: list[QuizQuestion] = []
    seen_stems: set[str] = set()
    for q in gen.questions:
        options = [_strip_letter(o) for o in q.options]
        stem = q.stem.strip()
        if not 1 <= q.excerpt <= len(excerpts):
            continue
        if len(options) != n_options or len({o.lower() for o in options}) != n_options or not all(options):
            continue
        if not 0 <= q.correct_index < n_options or not stem or stem.lower() in seen_stems or _BANNED.search(stem):
            continue
        seen_stems.add(stem.lower())
        # Doğru cevabın hep aynı yerde olmaması için şıkları karıştır.
        order = list(range(n_options))
        rng.shuffle(order)
        shuffled = [options[i] for i in order]
        e = excerpts[q.excerpt - 1]
        out.append(QuizQuestion(e.chunk_id, e.topic_id, stem, shuffled, order.index(q.correct_index), q.explanation.strip(),
                                q.hint.strip(), q.difficulty if q.difficulty in ("kolay", "orta", "zor") else "orta"))
    return out


def check(questions: list[GenQuestion], excerpts: list[Excerpt], exam_type: str, difficulty: str, rng: random.Random | None = None) -> list[QuizQuestion]:
    out = validate(GenQuiz(questions=questions), excerpts, option_count(exam_type), rng or random.Random())
    if difficulty in ("kolay", "orta", "zor"):
        for q in out:
            q.difficulty = difficulty
    return out


def generate(
    excerpts: list[Excerpt], count: int, exam_type: str, rng: random.Random | None = None,
    difficulty: str = "orta", avoid: list[str] | None = None,
) -> list[QuizQuestion]:
    gen = parse(build_prompt(excerpts, count, exam_type, difficulty, avoid), GenQuiz, system=SYSTEM, effort="high")
    return check(gen.questions, excerpts, exam_type, difficulty, rng)
