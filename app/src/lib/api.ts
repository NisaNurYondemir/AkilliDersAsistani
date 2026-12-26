import type { DocumentPickerAsset } from 'expo-document-picker';
import { Platform } from 'react-native';

import type { StoredSession } from './storage';
import type {
  Answer,
  ConceptMapView,
  Course,
  CourseStats,
  CourseDetail,
  CourseProgress,
  DayView,
  DocumentRow,
  ExamType,
  Flashcard,
  Job,
  JobKind,
  JobList,
  Length,
  OfflineCard,
  OpenQuestion,
  PageView,
  PlanDay,
  PlanSettings,
  Quiz,
  QuizQuestion,
  QuizSummary,
  ReminderInfo,
  ReviewResult,
  StudyPlan,
  SummaryInfo,
  SummaryView,
} from './types';

// Yayındaki web sürümünü sunucunun kendisi verir, bu yüzden API aynı adrestedir. Geliştirirken yerel sunucu kullanılır.
export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? (Platform.OS === 'web' && !__DEV__ ? '' : 'http://localhost:8000');

/** Sunucuya hiç ulaşılamadığında (internet yok, sunucu kapalı) atılır; çevrimdışı çalışma bunu yakalar. */
export class NetworkError extends Error {}

/** Cihazın saat dilimi, dakika cinsinden (Türkiye: 180). */
export const TZ = -new Date().getTimezoneOffset();

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setToken(t: string | null) {
  token = t;
}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new NetworkError(API_URL ? `Sunucuya ulaşılamadı (${API_URL}). Sunucu çalışıyor mu?` : 'Sunucuya ulaşılamadı. İnternet bağlantını kontrol edip tekrar dene.');
  }
  if (res.status === 401 && token) onUnauthorized?.();
  if (!res.ok) {
    let detail = `Sunucu hatası (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  register: (email: string, password: string) =>
    request<StoredSession>('/auth/register', { method: 'POST', body: JSON.stringify({ email, password }) }),
  login: (email: string, password: string) =>
    request<StoredSession>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  guest: () => request<StoredSession>('/auth/guest', { method: 'POST' }),
  courses: () => request<Course[]>('/courses'),
  createCourse: (name: string, exam_type: ExamType) =>
    request<Course>('/courses', { method: 'POST', body: JSON.stringify({ name, exam_type }) }),
  course: (id: string) => request<CourseDetail>(`/courses/${id}`),
  deleteCourse: (id: string) => request<{ deleted: boolean }>(`/courses/${id}`, { method: 'DELETE' }),
  deleteDocument: (id: string) => request<{ deleted: boolean }>(`/documents/${id}`, { method: 'DELETE' }),
  retryDocument: (id: string) => request<{ started: boolean }>(`/documents/${id}/retry`, { method: 'POST' }),
  ask: (courseId: string, question: string, history: { question: string; answer: string }[] = []) =>
    request<Answer>(`/courses/${courseId}/ask`, { method: 'POST', body: JSON.stringify({ question, history }) }),
  page: (docId: string, page: number, quote?: string) =>
    request<PageView>(`/documents/${docId}/pages/${page}${quote ? `?quote=${encodeURIComponent(quote)}` : ''}`),
  progress: (courseId: string) => request<CourseProgress>(`/courses/${courseId}/progress`),
  dueCards: (courseId: string, topicIds?: string[]) =>
    request<Flashcard[]>(`/courses/${courseId}/flashcards/due${topicIds?.length ? `?topics=${topicIds.join(',')}` : ''}`),
  reviewCard: (cardId: string, known: boolean, reviewedAt?: string) =>
    request<ReviewResult>(`/flashcards/${cardId}/review`, {
      method: 'POST',
      body: JSON.stringify({ known, reviewed_at: reviewedAt ?? null }),
    }),
  offlineCards: (courseId: string) => request<OfflineCard[]>(`/courses/${courseId}/flashcards/offline`),
  reminder: (at: Date) => request<ReminderInfo>(`/me/reminder?at=${encodeURIComponent(at.toISOString())}&tz=${TZ}`),
  setExamDate: (courseId: string, examDate: string | null) =>
    request<{ exam_date: string | null }>(`/courses/${courseId}/exam-date`, {
      method: 'PUT',
      body: JSON.stringify({ exam_date: examDate }),
    }),
  plan: (courseId: string) => request<StudyPlan>(`/courses/${courseId}/plan?tz=${TZ}`),
  createPlan: (courseId: string, body: PlanSettings & { topic_ids?: string[] }) =>
    request<StudyPlan>(`/courses/${courseId}/plan?tz=${TZ}`, { method: 'POST', body: JSON.stringify(body) }),
  savePlanDays: (courseId: string, days: PlanDay[]) =>
    request<StudyPlan>(`/courses/${courseId}/plan/days?tz=${TZ}`, { method: 'PUT', body: JSON.stringify({ days }) }),
  deletePlan: (courseId: string) => request<{ deleted: boolean }>(`/courses/${courseId}/plan`, { method: 'DELETE' }),
  stats: (courseId: string) => request<CourseStats>(`/courses/${courseId}/stats?tz=${TZ}`),
  planDay: (courseId: string, dayId: string) => request<DayView>(`/courses/${courseId}/plan/days/${dayId}?tz=${TZ}`),
  markRead: (courseId: string, dayId: string) => request<{ read: boolean }>(`/courses/${courseId}/plan/days/${dayId}/read`, { method: 'POST' }),
  setNoteLength: (courseId: string, note_length: Length) =>
    request<{ note_length: Length }>(`/courses/${courseId}/plan/note-length`, { method: 'PUT', body: JSON.stringify({ note_length }) }),
  dismissPlanNotice: (courseId: string) => request<unknown>(`/courses/${courseId}/plan/notice/dismiss`, { method: 'POST' }),
  summaries: (courseId: string) => request<SummaryInfo[]>(`/courses/${courseId}/summaries`),
  summary: (id: string) => request<SummaryView>(`/summaries/${id}`),
  deleteSummary: (id: string) => request<{ deleted: boolean }>(`/summaries/${id}`, { method: 'DELETE' }),
  conceptMap: (courseId: string) => request<ConceptMapView>(`/courses/${courseId}/concept-map`),
  startJob: (courseId: string, kind: JobKind, params: object) =>
    request<Job>(`/courses/${courseId}/jobs`, { method: 'POST', body: JSON.stringify({ kind, params }) }),
  jobs: () => request<JobList>('/jobs'),
  retryJob: (id: string) => request<Job>(`/jobs/${id}/retry`, { method: 'POST' }),
  dismissJob: (id: string) => request<unknown>(`/jobs/${id}/dismiss`, { method: 'POST' }),
  pushKey: () => request<{ key: string }>('/push/key'),
  pushSubscribe: (sub: PushSubscriptionJSON, hour: number) =>
    request<{ hour: number }>('/push/subscribe', { method: 'POST', body: JSON.stringify({ endpoint: sub.endpoint, keys: sub.keys, hour, tz: TZ }) }),
  pushUnsubscribe: (endpoint: string) => request<unknown>('/push/unsubscribe', { method: 'POST', body: JSON.stringify({ endpoint }) }),
  openQuestions: (courseId: string) => request<OpenQuestion[]>(`/courses/${courseId}/open-questions`),
  openQuestion: (id: string) => request<OpenQuestion>(`/open-questions/${id}`),
  answerOpenQuestion: (id: string, answer: string) =>
    request<OpenQuestion>(`/open-questions/${id}/answer`, { method: 'POST', body: JSON.stringify({ answer }) }),
  quizzes: (courseId: string) => request<QuizSummary[]>(`/courses/${courseId}/quizzes`),
  quiz: (quizId: string) => request<Quiz>(`/quizzes/${quizId}`),
  answerQuestion: (quizId: string, questionId: string, chosen_index: number) =>
    request<QuizQuestion>(`/quizzes/${quizId}/questions/${questionId}/answer`, {
      method: 'POST',
      body: JSON.stringify({ chosen_index }),
    }),
  hint: (quizId: string, questionId: string) => request<QuizQuestion>(`/quizzes/${quizId}/questions/${questionId}/hint`, { method: 'POST' }),
  flagQuestion: (quizId: string, questionId: string) =>
    request<QuizQuestion>(`/quizzes/${quizId}/questions/${questionId}/flag`, { method: 'POST' }),
  finishQuiz: (quizId: string) => request<Quiz>(`/quizzes/${quizId}/finish`, { method: 'POST' }),
  upload: async (courseId: string, asset: DocumentPickerAsset) => {
    const lower = asset.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.pptx')) {
      throw new Error('Yalnızca PDF ve PPTX dosyaları yüklenebilir.');
    }
    const form = new FormData();
    if (Platform.OS === 'web' && asset.file) {
      form.append('file', asset.file, asset.name);
    } else {
      // React Native'de dosya {uri, name, type} nesnesiyle eklenir.
      form.append('file', { uri: asset.uri, name: asset.name, type: asset.mimeType ?? 'application/octet-stream' } as unknown as Blob);
    }
    return request<DocumentRow>(`/courses/${courseId}/documents`, { method: 'POST', body: form });
  },
};

export const ACCEPTED_TYPES = [
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
];
