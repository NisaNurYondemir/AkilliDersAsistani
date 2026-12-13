-- Akıllı Ders Asistanı: veritabanı şeması (PostgreSQL 16 + pgvector)
-- Docker ilk açılışta bu dosyayı otomatik çalıştırır.
create extension if not exists vector;
create extension if not exists pgcrypto;

create table users (
  id uuid primary key default gen_random_uuid(),
  email text not null unique,
  password_hash text not null,
  created_at timestamptz not null default now()
);

-- Ders: bir öğrencinin bir dersi (ör. "Yapay Zeka", "YKS Biyoloji")
create table courses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users on delete cascade,
  name text not null,
  exam_type text not null default 'universite' check (exam_type in ('universite', 'yks')),
  created_at timestamptz not null default now()
);

-- Yüklenen dosya (PDF veya PPTX); dosyanın kendisi sunucunun uploads klasöründe durur
create table documents (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  file_name text not null,
  storage_path text not null,
  page_count int,
  status text not null default 'yukleniyor'
    check (status in ('yukleniyor', 'okunuyor', 'konular', 'hazir', 'hata')),
  error text,
  note text,                       -- işlem sırasında ilerleme notu (ör. "Taranmış sayfalar okunuyor: 5/40")
  created_at timestamptz not null default now()
);

-- Konu başlığı (yüklemeden sonra çıkarılır, öğrenci düzenleyebilir)
create table topics (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  title text not null,
  position int not null default 0
);

-- Sayfa numaralı metin parçası; soru cevap, test ve kartların kaynağı
create table chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references documents on delete cascade,
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_id uuid references topics on delete set null,
  page int not null,
  content text not null,
  ocr boolean not null default false,
  embedding vector(768) not null  -- paraphrase-multilingual-mpnet-base-v2
);
create index on chunks using hnsw (embedding vector_cosine_ops);
create index on chunks (course_id);

-- Flashcard
create table flashcards (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_id uuid references topics on delete set null,
  chunk_id uuid references chunks on delete set null,
  front text not null,
  back text not null,
  known_streak int not null default 0,
  due_at timestamptz not null default now()
);

-- Test ve soruları
create table quizzes (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  mode text not null check (mode in ('sinav', 'calisma')),
  created_at timestamptz not null default now(),
  finished_at timestamptz
);

create table questions (
  id uuid primary key default gen_random_uuid(),
  quiz_id uuid not null references quizzes on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_id uuid references topics on delete set null,
  chunk_id uuid references chunks on delete set null,
  position int not null,
  stem text not null,
  options jsonb not null,          -- ["A şıkkı", "B şıkkı", ...] 4 veya 5 şık
  correct_index int not null,
  explanation text not null,
  chosen_index int,
  flagged boolean not null default false  -- "Bu soru hatalı"
);

-- Yanlış takibi: konu bazında son 10 cevabın doğruluğu
create view topic_accuracy as
select user_id, topic_id,
       count(*) filter (where chosen_index = correct_index) as correct,
       count(*) as answered
from (
  select qs.user_id, qs.topic_id, qs.chosen_index, qs.correct_index,
         row_number() over (partition by qs.user_id, qs.topic_id
                            order by qz.created_at desc, qs.position) as rn
  from questions qs
  join quizzes qz on qz.id = qs.quiz_id
  where qs.chosen_index is not null and not qs.flagged
) son
where rn <= 10
group by user_id, topic_id;
