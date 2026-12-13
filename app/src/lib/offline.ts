/** Çevrimdışı flashcard: kartlar cihazda saklanır, internetsiz yapılan tekrarlar kuyruğa alınıp sonra eşitlenir. */
import AsyncStorage from '@react-native-async-storage/async-storage';

import { NetworkError, api } from './api';
import type { OfflineCard } from './types';

const cardsKey = (courseId: string) => `kartlar:${courseId}`;
const QUEUE_KEY = 'kart-tekrar-kuyrugu';

// Sunucudaki takvimle aynı: 1, 3, 7 gün; "Tekrar göster" 10 dakika.
const INTERVAL_DAYS = [1, 3, 7];
const AGAIN_MINUTES = 10;
export const LEARNED_STREAK = 3;

export type PendingReview = { card_id: string; course_id: string; known: boolean; reviewed_at: string };

async function readJSON<T>(key: string, fallback: T): Promise<T> {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

async function writeJSON(key: string, value: unknown) {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(value));
  } catch {}
}

export async function cachedCards(courseId: string): Promise<{ cards: OfflineCard[]; savedAt: string | null }> {
  return readJSON(cardsKey(courseId), { cards: [], savedAt: null });
}

export async function saveCards(courseId: string, cards: OfflineCard[]) {
  await writeJSON(cardsKey(courseId), { cards, savedAt: new Date().toISOString() });
}

export async function pendingReviews(): Promise<PendingReview[]> {
  return readJSON<PendingReview[]>(QUEUE_KEY, []);
}

/** Kuyruktaki tekrarları sunucuya gönderir. Gönderilemeyenler kuyrukta kalır. */
export async function syncReviews(): Promise<number> {
  const queue = await pendingReviews();
  if (!queue.length) return 0;
  const left: PendingReview[] = [];
  let sent = 0;
  for (let i = 0; i < queue.length; i++) {
    const r = queue[i];
    try {
      await api.reviewCard(r.card_id, r.known, r.reviewed_at);
      sent++;
    } catch (e) {
      if (e instanceof NetworkError) {
        left.push(...queue.slice(i)); // bağlantı yok: kalanları sonra dene
        break;
      }
      // Kart silinmiş vb.: bu tekrarı at.
    }
  }
  await writeJSON(QUEUE_KEY, left);
  return sent;
}

/** Sunucudan güncel kartları alıp cihaza yazar; önce bekleyen tekrarları eşitler. */
export async function refreshCards(courseId: string): Promise<OfflineCard[]> {
  await syncReviews();
  const cards = await api.offlineCards(courseId);
  await saveCards(courseId, cards);
  return cards;
}

/** Tekrarı kartın cihazdaki kopyasına uygular (sunucudaki takvimle aynı kurallar). */
export async function applyLocal(courseId: string, card: OfflineCard, known: boolean, now = new Date()): Promise<{ learned: boolean }> {
  const streak = known ? card.known_streak + 1 : 0;
  const due = new Date(now);
  if (known) due.setDate(due.getDate() + INTERVAL_DAYS[Math.min(streak, 3) - 1]);
  else due.setMinutes(due.getMinutes() + AGAIN_MINUTES);

  const { cards } = await cachedCards(courseId);
  const updated = cards
    .map((c) => (c.id === card.id ? { ...c, known_streak: streak, due_at: due.toISOString() } : c))
    .filter((c) => c.known_streak < LEARNED_STREAK);
  await saveCards(courseId, updated);
  return { learned: streak >= LEARNED_STREAK };
}

/** İnternet yokken: yerel kopyayı günceller ve tekrarı sonra gönderilmek üzere kuyruğa ekler. */
export async function reviewOffline(courseId: string, card: OfflineCard, known: boolean): Promise<{ learned: boolean }> {
  const now = new Date();
  const result = await applyLocal(courseId, card, known, now);
  const queue = await pendingReviews();
  queue.push({ card_id: card.id, course_id: courseId, known, reviewed_at: now.toISOString() });
  await writeJSON(QUEUE_KEY, queue);
  return result;
}

export function dueNow(cards: OfflineCard[], topicIds?: string[]): OfflineCard[] {
  const now = Date.now();
  return cards
    .filter((c) => new Date(c.due_at).getTime() <= now && (!topicIds?.length || (c.topic_id && topicIds.includes(c.topic_id))))
    .sort((a, b) => new Date(a.due_at).getTime() - new Date(b.due_at).getTime());
}
