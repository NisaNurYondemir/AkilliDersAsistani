/**
 * Günlük çalışma bildirimi, öğrencinin seçtiği saatte.
 * Web'de bildirimi sunucu gönderir (web push), telefonda uygulama yerel bildirim kurar.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';

import { api } from './api';

const KEY = 'hatirlatma-ayari';
const DAYS_AHEAD = 7; // telefonda uygulama açılmasa da bu kadar gün hatırlatılır
export type ReminderSettings = { enabled: boolean; hour: number };
const DEFAULT: ReminderSettings = { enabled: false, hour: 19 };

const web = Platform.OS === 'web';
export const remindersSupported = !web || (typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window);

export async function loadReminderSettings(): Promise<ReminderSettings> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? { ...DEFAULT, ...JSON.parse(raw) } : DEFAULT;
  } catch {
    return DEFAULT;
  }
}

/** Ayarı kaydeder; açılıyorsa bildirim izni ister. İzin verilmezse false döner. */
export async function saveReminderSettings(s: ReminderSettings): Promise<boolean> {
  const granted = !s.enabled || (await askPermission());
  if (!granted) s = { ...s, enabled: false };
  if (web) await syncPush(s);
  await AsyncStorage.setItem(KEY, JSON.stringify(s)).catch(() => {});
  await scheduleNextReminder();
  return granted;
}

async function askPermission(): Promise<boolean> {
  if (web) return (await Notification.requestPermission()) === 'granted';
  const N = await notifications();
  return (await N.getPermissionsAsync()).granted || (await N.requestPermissionsAsync()).granted;
}

// --- Web --------------------------------------------------------------------

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const raw = atob(base64url.replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

async function syncPush(s: ReminderSettings) {
  const reg = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!s.enabled) {
    if (sub) {
      await api.pushUnsubscribe(sub.endpoint);
      await sub.unsubscribe();
    }
    return;
  }
  if (!sub) {
    const { key } = await api.pushKey();
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
  }
  await api.pushSubscribe(sub.toJSON(), s.hour);
}

const pad = (n: number) => String(n).padStart(2, '0');

/** Her gün tekrarlanan, alarmlı takvim etkinliği (.ics); bildirim desteklemeyen cihazlar için. */
export function downloadCalendar(courseName: string, hour: number, first: string, last: string) {
  const day = first.replace(/-/g, '');
  const text = courseName.replace(/([,;\\])/g, '\\$1');
  const ics = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Akilli Ders Asistani//TR',
    'BEGIN:VEVENT',
    `UID:${Date.now()}@akilli-ders-asistani`,
    `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, '')}`,
    `DTSTART:${day}T${pad(hour)}0000`,
    'DURATION:PT45M',
    `RRULE:FREQ=DAILY;UNTIL=${last.replace(/-/g, '')}T235959`,
    `SUMMARY:${text}: günlük çalışma`,
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    'DESCRIPTION:Günlük çalışma zamanı',
    'TRIGGER:PT0M',
    'END:VALARM',
    'END:VEVENT',
    'END:VCALENDAR',
  ].join('\r\n');
  const url = URL.createObjectURL(new Blob([ics], { type: 'text/calendar' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'calisma-hatirlatmasi.ics';
  a.click();
  URL.revokeObjectURL(url);
}

// --- Telefon ------------------------------------------------------------------

async function notifications() {
  // Web'de bu modül yüklenmez.
  const N = await import('expo-notifications');
  N.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
  if (Platform.OS === 'android') {
    await N.setNotificationChannelAsync('tekrar', { name: 'Günlük çalışma', importance: N.AndroidImportance.DEFAULT });
  }
  return N;
}

function nextAt(hour: number): Date {
  const at = new Date();
  at.setHours(hour, 0, 0, 0);
  if (at.getTime() <= Date.now() + 60_000) at.setDate(at.getDate() + 1);
  return at;
}

/** Yerel bildirimleri yeniden kurar. Uygulama açıldıkça çağrılır; ilk bildirim o günün işini söyler, sonrakiler geneldir. */
export async function scheduleNextReminder(): Promise<void> {
  if (web) return;
  try {
    const N = await notifications();
    await N.cancelAllScheduledNotificationsAsync();
    const s = await loadReminderSettings();
    if (!s.enabled) return;
    const first = nextAt(s.hour);
    const { message } = await api.reminder(first);
    for (let i = 0; i < DAYS_AHEAD; i++) {
      const content = i === 0 ? message : { title: 'Çalışma zamanı', body: 'Günlük çalışman seni bekliyor.', url: '/derslerim' };
      if (!content) continue; // o gün yapılacak iş yok
      const date = new Date(first);
      date.setDate(date.getDate() + i);
      await N.scheduleNotificationAsync({
        content: { title: content.title, body: content.body, data: { url: content.url } },
        trigger: { type: N.SchedulableTriggerInputTypes.DATE, date, channelId: 'tekrar' },
      });
    }
  } catch {
    // çevrimdışıyken ya da izin yokken sessizce geç
  }
}
