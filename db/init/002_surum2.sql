-- 2. sürüm: çalışma takvimi, ilerleme paneli, özet/kavram haritası, açık uçlu sorular.
-- Bu dosya tekrar tekrar çalıştırılabilir; sunucu her açılışta çalıştırır, böylece eski kurulumlar da güncellenir.

alter table documents add column if not exists note text;
alter table courses add column if not exists exam_date date;
alter table questions add column if not exists answered_at timestamptz;

-- Flashcard tekrar geçmişi (çalışma serisi ve haftalık özet için)
create table if not exists reviews (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users on delete cascade,
  course_id uuid not null references courses on delete cascade,
  card_id uuid references flashcards on delete set null,
  known boolean not null,
  created_at timestamptz not null default now()
);
create index if not exists reviews_user_time on reviews (user_id, created_at);

-- Dosya özeti
create table if not exists summaries (
  document_id uuid primary key references documents on delete cascade,
  user_id uuid not null references users on delete cascade,
  content jsonb not null,
  created_at timestamptz not null default now()
);

-- Ders kavram haritası
create table if not exists concept_maps (
  course_id uuid primary key references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  content jsonb not null,
  created_at timestamptz not null default now()
);

-- Açık uçlu sorular ve yapay zeka puanı
create table if not exists open_questions (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references users on delete cascade,
  topic_id uuid references topics on delete set null,
  chunk_id uuid references chunks on delete set null,
  question text not null,
  reference text not null,          -- örnek cevap
  key_points jsonb not null,        -- cevapta olması gereken noktalar
  answer text,
  score int,                        -- 0-100
  feedback text,
  covered jsonb,
  missing jsonb,
  created_at timestamptz not null default now(),
  answered_at timestamptz
);

-- Yanlış takibi: test soruları ve açık uçlu sorular (60 puan ve üstü doğru sayılır), son 10 cevap
create or replace view topic_accuracy as
select user_id, topic_id,
       count(*) filter (where ok) as correct,
       count(*) as answered
from (
  select user_id, topic_id, ok,
         row_number() over (partition by user_id, topic_id order by at desc) as rn
  from (
    select qs.user_id, qs.topic_id, qs.chosen_index = qs.correct_index as ok,
           coalesce(qs.answered_at, qz.created_at) + qs.position * interval '1 millisecond' as at
    from questions qs join quizzes qz on qz.id = qs.quiz_id
    where qs.chosen_index is not null and not qs.flagged
    union all
    select user_id, topic_id, score >= 60, answered_at
    from open_questions where score is not null
  ) hepsi
) son
where rn <= 10
group by user_id, topic_id;
