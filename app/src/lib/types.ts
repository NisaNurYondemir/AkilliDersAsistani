export type ExamType = 'universite' | 'yks';

export type Course = {
  id: string;
  name: string;
  exam_type: ExamType;
  created_at: string;
  document_count?: number;
  exam_date?: string | null;
};

export type DocStatus = 'yukleniyor' | 'okunuyor' | 'konular' | 'hazir' | 'hata';

export type DocumentRow = {
  id: string;
  file_name: string;
  page_count: number | null;
  status: DocStatus;
  error: string | null;
  note?: string | null;
  created_at: string;
};

export type Topic = { id: string; title: string; position: number; document_id: string | null };

export const statusLabel: Record<DocStatus, string> = {
  yukleniyor: 'Yükleniyor',
  okunuyor: 'Okunuyor',
  konular: 'Konular çıkarılıyor',
  hazir: 'Hazır',
  hata: 'Hata',
};

export type CourseDetail = Course & { documents: DocumentRow[]; topics: Topic[] };

export type Source = { document_id: string; file_name: string; page: number; quote: string };
/** origin: 'kaynak' = yüklenen dosyadan, 'genel' = yapay zekanın genel bilgisi */
export type AnswerPart = { origin: 'kaynak' | 'genel'; text: string; sources: Source[] };
export type Answer = { parts: AnswerPart[] };

export type PageView = {
  document_id: string;
  course_id: string;
  file_name: string;
  page: number;
  page_count: number;
  text: string;
  image: string | null;
  highlighted: boolean;
  ocr?: boolean;
};

export type QuizMode = 'sinav' | 'calisma';
/** karisik: kolaydan zora */
export type Difficulty = 'karisik' | 'kolay' | 'orta' | 'zor';

export type QuizSource = { document_id: string; file_name: string; page: number };

export type QuizQuestion = {
  id: string;
  position: number;
  stem: string;
  options: string[];
  chosen_index: number | null;
  flagged: boolean;
  difficulty: Exclude<Difficulty, 'karisik'>;
  has_hint: boolean;
  hint_used: boolean;
  hint: string | null;
  topic_id: string | null;
  topic_title: string | null;
  // Yalnızca cevap açıldığında gelir (çalışma modunda cevaptan sonra, sınav modunda test bitince).
  correct_index?: number;
  explanation?: string;
  source?: QuizSource | null;
};

export type QuizScore = { correct: number; wrong: number; blank: number; total: number };

export type Quiz = {
  id: string;
  course_id: string;
  course_name: string;
  exam_type: ExamType;
  mode: QuizMode;
  purpose: QuizPurpose;
  day_id: string | null;
  created_at: string;
  finished_at: string | null;
  questions: QuizQuestion[];
  score?: QuizScore;
};

/** gun: planın günlük testi, tekrar: önceki yanlışların testi */
export type QuizPurpose = 'serbest' | 'gun' | 'tekrar';
export type QuizSummary = { id: string; mode: QuizMode; purpose: QuizPurpose; created_at: string; finished_at: string | null; total: number; correct: number };

export type Level = 'zayif' | 'orta' | 'iyi';

export const levelLabel: Record<Level, string> = { zayif: 'Zayıf', orta: 'Orta', iyi: 'İyi' };

export type TopicProgress = {
  id: string;
  title: string;
  correct: number;
  answered: number;
  accuracy: number | null;
  level: Level | null;
  cards: number;
  learned: number;
  due: number;
};

export type CourseProgress = {
  topics: TopicProgress[];
  weak: TopicProgress[];
  cards: { total: number; learned: number; due: number; running: boolean; error: string | null };
};

export type Flashcard = {
  id: string;
  front: string;
  back: string;
  known_streak: number;
  topic_id: string | null;
  topic_title: string | null;
  source: QuizSource | null;
};

export type ReviewResult = { id: string; known_streak: number; due_at: string; learned: boolean };

// --- 2. sürüm ---

export type PlanKind = 'calisma' | 'test' | 'tekrar' | 'bos';
export type Length = 'kisa' | 'orta' | 'uzun';
export const LENGTHS: { id: Length; label: string }[] = [
  { id: 'kisa', label: 'Kısa' },
  { id: 'orta', label: 'Orta' },
  { id: 'uzun', label: 'Uzun' },
];
// Yeni eklenen günün kimliğini sunucu verir. missed: çalışılmadan geçti, konuları dağıtıldı.
export type PlanDay = { id?: string; date: string; kind: PlanKind; topic_ids: string[]; done: boolean; missed?: boolean };
export type PlanSettings = { study_days: number; review_days: number; topic_days: number; note_length: Length };
export type StudyPlan = {
  today: string;
  exam_date: string | null;
  settings: PlanSettings | null;
  days: PlanDay[];
  current_day_id: string | null;
  /** Notu ve testi önceden hazırlanmış günler. */
  ready_day_ids: string[];
  notice: { days: string[]; topics: number } | null;
};
export type DayPack = {
  length: Length;
  note: { topic_id: string; title: string; text: string; extra: string; document_id: string; page: number }[] | null;
  read: boolean;
  quiz_id: string;
  quiz_done: boolean;
  review: { topic_id: string; title: string; brief: string }[] | null;
  review_quiz_id: string | null;
  review_done: boolean;
};
export type DayView = {
  today: string;
  day: PlanDay & { id: string };
  number: number;
  total: number;
  note_length: Length;
  locked: boolean;
  next_day_id: string | null;
  pack: DayPack | null;
};
export const kindLabel: Record<PlanKind, string> = { calisma: 'Konu çalışma', test: 'Test', tekrar: 'Tekrar', bos: 'Boş gün' };

export type DayActivity = { date: string; questions: number; correct: number; open_answers: number; cards: number };
export type WeekSummary = {
  questions: number;
  correct: number;
  accuracy: number | null;
  open_answers: number;
  cards: number;
  active_days: number;
};
export type CourseStats = {
  today: string;
  streak: number;
  longest_streak: number;
  studied_today: boolean;
  days: DayActivity[];
  this_week: WeekSummary;
  last_week: WeekSummary;
  topics: TopicProgress[];
};

type Ref = { document_id: string; page: number };
export type SummaryInfo = { id: string; course_id: string; documents: { id: string; file_name: string }[]; length: Length; created_at: string };
export type SummaryView = SummaryInfo & {
  summary: {
    course?: string;
    summary: string;
    sections: ({ title: string; text: string; extra: string } & Ref)[];
    key_points: ({ text: string } & Ref)[];
    concepts: ({ name: string; definition: string } & Ref)[];
  };
};

export type MapTopic = { topic_id: string; title: string; concepts: string[] };
export type ConceptMap = { groups: { title: string; topics: MapTopic[] }[]; links: { source: string; target: string; label: string }[] };
export type ConceptMapView = { map: ConceptMap | null; created_at: string | null };

export type JobKind = 'test' | 'ozet' | 'kart' | 'harita' | 'acik' | 'gun';
export type Job = {
  id: string;
  course_id: string;
  course_name: string;
  kind: JobKind;
  params: { topic_ids?: string[] | null; day_id?: string };
  status: 'suruyor' | 'hazir' | 'hata';
  result: { quiz_id?: string; summary_id?: string; question_id?: string; day_id?: string; added?: number } | null;
  error: string | null;
  /** Öğrenci istemeden, önceden hazırlanan gün. */
  auto: boolean;
  created_at: string;
};
export type JobList = { jobs: Job[]; usage: { limit: number; used: number } };

export type OpenQuestion = {
  id: string;
  course_id: string;
  question: string;
  topic_id: string | null;
  topic_title: string | null;
  answer: string | null;
  score: number | null;
  created_at: string;
  answered_at: string | null;
  feedback?: string;
  covered?: string[];
  missing?: string[];
  reference?: string;
  key_points?: string[];
  source?: QuizSource | null;
};

export type OfflineCard = Flashcard & { due_at: string };
export type ReminderInfo = { at: string; message: { title: string; body: string; url: string } | null };
