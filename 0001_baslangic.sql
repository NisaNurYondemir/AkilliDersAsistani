-- Akıllı Ders Asistanı: başlangıç şeması
create extension if not exists vector;

-- Ders: bir öğrencinin bir dersi (ör. "Yapay Zeka", "YKS Matematik")
create table courses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  name text not null,
  exam_type text not null default 'universite' check (exam_type in ('universite', 'yks')),
  created_at timestamptz not null default now()
);

-- Yüklenen dosya (PDF veya PPTX)
create table documents (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  file_name text not null,
  storage_path text not null,
  page_count int,
  status text not null default 'yukleniyor'
    check (status in ('yukleniyor', 'okunuyor', 'konular', 'hazir', 'hata')),
  error text,
  created_at timestamptz not null default now()
);

-- Konu başlığı (yüklemeden sonra çıkarılır, öğrenci düzenleyebilir)
create table topics (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  title text not null,
  position int not null default 0
);

-- Sayfa numaralı metin parçası; soru cevap, test ve kartların kaynağı
create table chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references documents on delete cascade,
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  topic_id uuid references topics on delete set null,
  page int not null,
  content text not null,
  ocr boolean not null default false,
  embedding vector(768)  -- multilingual-e5-base
);
create index on chunks using hnsw (embedding vector_cosine_ops);

-- Flashcard
create table flashcards (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references courses on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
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
  user_id uuid not null references auth.users on delete cascade,
  mode text not null check (mode in ('sinav', 'calisma')),
  created_at timestamptz not null default now(),
  finished_at timestamptz
);

create table questions (
  id uuid primary key default gen_random_uuid(),
  quiz_id uuid not null references quizzes on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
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

-- Yanlış takibi: konu bazında son cevaplar questions tablosundan hesaplanır
create view topic_accuracy with (security_invoker = true) as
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

-- Her öğrenci yalnızca kendi verisini görür
alter table courses enable row level security;
alter table documents enable row level security;
alter table topics enable row level security;
alter table chunks enable row level security;
alter table flashcards enable row level security;
alter table quizzes enable row level security;
alter table questions enable row level security;

create policy "kendi dersleri" on courses for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi dosyalari" on documents for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi konulari" on topics for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi parcalari" on chunks for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi kartlari" on flashcards for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi testleri" on quizzes for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "kendi sorulari" on questions for all using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Dosya deposu
insert into storage.buckets (id, name, public) values ('ders-dosyalari', 'ders-dosyalari', false);
create policy "kendi klasoru" on storage.objects for all
  using (bucket_id = 'ders-dosyalari' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'ders-dosyalari' and (storage.foldername(name))[1] = auth.uid()::text);
