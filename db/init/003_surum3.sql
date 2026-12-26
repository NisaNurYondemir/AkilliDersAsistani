-- 3. sürüm: Gemini vektörleri, dosyaların veritabanında saklanması, düzenlenebilir plan, kullanım sınırı.
-- Bu dosya tekrar tekrar çalıştırılabilir; sunucu her açılışta çalıştırır.

-- Vektör üretilemezse (kota dolarsa) parça yine kaydedilir ve kelime aramasıyla bulunur.
alter table chunks alter column embedding drop not null;
-- Vektörü üreten model. Farklı modellerin vektörleri birbiriyle karşılaştırılamaz.
alter table chunks add column if not exists embed_model text not null default 'paraphrase-multilingual-mpnet-base-v2';
create index if not exists chunks_metin on chunks using gin (to_tsvector('turkish', content));

-- Dosyanın kendisi: ücretsiz barındırmada disk kalıcı olmadığı için veritabanında da durur.
create table if not exists files (
  document_id uuid primary key references documents on delete cascade,
  data bytea not null
);

-- Öğrencinin oluşturup elle düzenleyebildiği çalışma planı
create table if not exists study_plans (
  course_id uuid primary key references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  settings jsonb not null,         -- {"study_days", "review_days", "topic_days"}
  days jsonb not null,             -- [{"date", "kind", "topic_ids", "done"}]
  created_at timestamptz not null default now()
);

-- Kişi başı günlük yapay zeka isteği (ortak Gemini kotasını bir kişi bitirmesin)
create table if not exists ai_usage (
  user_id uuid not null references users on delete cascade,
  day date not null,
  used int not null default 0,
  primary key (user_id, day)
);
