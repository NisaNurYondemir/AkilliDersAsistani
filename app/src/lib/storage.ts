import AsyncStorage from '@react-native-async-storage/async-storage';

const KEY = 'ders-asistani-oturum';

export type StoredSession = { token: string; user: { id: string; email: string } };

export async function loadSession(): Promise<StoredSession | null> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as StoredSession) : null;
  } catch {
    return null;
  }
}

export async function saveSession(s: StoredSession | null) {
  try {
    if (s) await AsyncStorage.setItem(KEY, JSON.stringify(s));
    else await AsyncStorage.removeItem(KEY);
  } catch {}
}
