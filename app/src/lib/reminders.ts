/** Tekrar hatırlatmaları: her gün seçilen saatte, o saatte bekleyen kart varsa yerel bildirim. */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';

import { api } from './api';

const KEY = 'hatirlatma-ayari';
export type ReminderSettings = { enabled: boolean; hour: number };
const DEFAULT: ReminderSettings = { enabled: false, hour: 19 };

export const remindersSupported = Platform.OS !== 'web';

export async function loadReminderSettings(): Promise<ReminderSettings> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? { ...DEFAULT, ...JSON.parse(raw) } : DEFAULT;
  } catch {
    return DEFAULT;
  }
}

async function notifications() {
  // Web'de bu modül yüklenmez.
  const N = await import('expo-notifications');
  N.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: false,
      shouldSetBadge: false,
    }),
  });
  if (Platform.OS === 'android') {
    await N.setNotificationChannelAsync('tekrar', { name: 'Tekrar hatırlatmaları', importance: N.AndroidImportance.DEFAULT });
  }
  return N;
}

/** Ayarı kaydeder; açılıyorsa bildirim izni ister. İzin verilmezse false döner. */
export async function saveReminderSettings(s: ReminderSettings): Promise<boolean> {
  if (s.enabled && remindersSupported) {
    const N = await notifications();
    const perm = await N.getPermissionsAsync();
    const granted = perm.granted || (await N.requestPermissionsAsync()).granted;
    if (!granted) {
      s = { ...s, enabled: false };
      await AsyncStorage.setItem(KEY, JSON.stringify(s)).catch(() => {});
      await scheduleNextReminder();
      return false;
    }
  }
  await AsyncStorage.setItem(KEY, JSON.stringify(s)).catch(() => {});
  await scheduleNextReminder();
  return true;
}

function nextAt(hour: number): Date {
  const at = new Date();
  at.setHours(hour, 0, 0, 0);
  if (at.getTime() <= Date.now() + 60_000) at.setDate(at.getDate() + 1);
  return at;
}

/**
 * Bekleyen hatırlatmayı yeniden kurar. Uygulama her açıldığında ve kart çalışıldıktan sonra çağrılır;
 * böylece bildirimdeki kart sayısı günceldir. Sonraki hatırlatma saatinde bekleyecek kart yoksa bildirim kurulmaz.
 */
export async function scheduleNextReminder(): Promise<{ at: Date; total: number } | null> {
  if (!remindersSupported) return null;
  try {
    const N = await notifications();
    await N.cancelAllScheduledNotificationsAsync();
    const s = await loadReminderSettings();
    if (!s.enabled) return null;
    const at = nextAt(s.hour);
    const info = await api.reminder(at);
    if (info.total === 0) return { at, total: 0 };
    const top = info.courses[0];
    await N.scheduleNotificationAsync({
      content: {
        title: 'Tekrar zamanı',
        body:
          info.courses.length === 1
            ? `${top.name}: ${info.total} flashcard tekrar bekliyor.`
            : `${info.total} flashcard tekrar bekliyor (en çok: ${top.name}).`,
        data: { courseId: top.id },
      },
      trigger: { type: N.SchedulableTriggerInputTypes.DATE, date: at, channelId: 'tekrar' },
    });
    return { at, total: info.total };
  } catch {
    return null; // çevrimdışıyken ya da izin yokken sessizce geç
  }
}
