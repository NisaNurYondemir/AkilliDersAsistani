-- 4. sürüm: günlük çalışma akışı, soru bankası, ipucu, arka plan işleri, çok kaynaklı özet.
-- Bu dosya tekrar tekrar çalıştırılabilir ve mevcut verileri korur; sunucu her açılışta çalıştırır.

alter table questions add column if not exists difficulty text not null default 'orta';
alter table questions add column if not exists hint text not null default '';
alter table questions add column if not exists hint_used boolean not null default false;
-- Yanlış ya da ipuculu sorunun konusu tekrar edilince dolar.
alter table questions add column if not exists reviewed_at timestamptz;

-- purpose: serbest (öğrencinin başlattığı), gun (planın günlük testi), tekrar (önceki yanlışların testi)
alter table quizzes add column if not exists purpose text not null default 'serbest';
alter table quizzes add column if not exists day_id uuid;

-- Üretilip henüz sorulmamış sorular: tek istekte fazladan soru üretilir, sonraki testler buradan kurulur.
create table if not exists question_bank (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_id uuid references topics on delete cascade,
  chunk_id uuid references chunks on delete cascade,
  stem text not null,
  options jsonb not null,
  correct_index int not null,
  explanation text not null,
  hint text not null default '',
  difficulty text not null default 'orta',
  created_at timestamptz not null default now()
);
create index if not exists question_bank_course on question_bank (course_id, topic_id);

-- Konunun çalışma notu; aynı konu yeniden gelince tekrar üretilmez.
create table if not exists topic_notes (
  topic_id uuid not null references topics on delete cascade,
  length text not null,
  user_id uuid not null references users on delete cascade,
  content jsonb not null,          -- {"text", "extra", "brief", "document_id", "page"}
  created_at timestamptz not null default now(),
  primary key (topic_id, length)
);

-- Sohbetin hakkı ayrı sayılır.
alter table ai_usage add column if not exists chat int not null default 0;

alter table study_plans add column if not exists notice jsonb;  -- dağıtılan günlerin bildirimi

-- Plan gününün hazırlanmış içeriği
create table if not exists day_packs (
  day_id uuid primary key,
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_ids jsonb not null,
  length text not null default 'orta',
  note jsonb,                      -- [{"topic_id", "title", "text", "extra", ...}]
  read_at timestamptz,
  quiz_id uuid references quizzes on delete set null,
  review jsonb,                    -- [{"topic_id", "title", "brief"}]
  review_quiz_id uuid references quizzes on delete set null,
  created_at timestamptz not null default now()
);

-- Bir ya da daha çok kaynağın özeti
create table if not exists course_summaries (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  document_ids jsonb not null,
  length text not null default 'orta',
  content jsonb not null,
  created_at timestamptz not null default now()
);
-- Önceki sürümün dosya özetleri yeni listeye taşınır.
with eski as (delete from summaries returning document_id, user_id, content, created_at)
insert into course_summaries (course_id, user_id, document_ids, content, created_at)
select d.course_id, e.user_id, jsonb_build_array(e.document_id::text), e.content, e.created_at
from eski e join documents d on d.id = e.document_id;

-- Arka planda hazırlanan işler
create table if not exists jobs (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  kind text not null,
  params jsonb not null,
  status text not null default 'suruyor' check (status in ('suruyor', 'hazir', 'hata')),
  result jsonb,
  error text,
  dismissed boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists jobs_user on jobs (user_id, created_at);

-- Günlük çalışma bildirimi (tarayıcı bildirimi aboneliği)
create table if not exists push_subscriptions (
  endpoint text primary key,
  user_id uuid not null references users on delete cascade,
  keys jsonb not null,             -- {"p256dh", "auth"}
  hour int not null check (hour between 0 and 23),
  tz int not null default 180,     -- UTC'den fark, dakika
  sent_on date                     -- bugünkü bildirim gönderildiyse bugünün tarihi
);

-- Sunucunun kendi ürettiği anahtarlar (bildirim imzası)
create table if not exists app_keys (
  name text primary key,
  value text not null
);
