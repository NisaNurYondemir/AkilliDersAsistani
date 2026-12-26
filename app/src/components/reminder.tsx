import { useEffect, useState } from 'react';
import { Platform, View } from 'react-native';

import { message } from '../lib/nav';
import { type ReminderSettings, downloadCalendar, loadReminderSettings, remindersSupported, saveReminderSettings } from '../lib/reminders';
import { colors, tints } from '../lib/theme';
import { Accordion, Button, ErrorNote, Stepper, T, styles } from './ui';

/** Günlük çalışma bildirimi: saati öğrenci seçer. calendar verilirse takvim dosyası da indirilebilir. */
export function Reminder({ calendar }: { calendar?: { courseName: string; first: string; last: string } }) {
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [hour, setHour] = useState(19);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadReminderSettings().then((s) => {
      setSettings(s);
      setHour(s.hour);
    });
  }, []);

  async function save(next: ReminderSettings) {
    setBusy(true);
    setNote(null);
    setError(null);
    try {
      const ok = await saveReminderSettings(next);
      setSettings(ok ? next : { ...next, enabled: false });
      if (!ok) setError('Bildirim izni verilmedi. Tarayıcının ya da telefonun ayarlarından bu uygulamaya izin verip tekrar dene.');
      else setNote(next.enabled ? `Kaydedildi. Her gün saat ${next.hour}.00 için bildirim gelecek.` : 'Bildirim kapatıldı.');
    } catch (e) {
      setError(message(e, 'Bildirim ayarlanamadı.'));
    } finally {
      setBusy(false);
    }
  }

  if (!settings) return null;
  return (
    <Accordion title="Günlük çalışma bildirimi" subtitle={settings.enabled ? `Her gün saat ${settings.hour}.00` : 'Kapalı, saatini sen seç'}>
      <Stepper label="Bildirim saati" value={hour} min={0} max={23} unit=".00" onChange={setHour} />
      <View style={styles.wrap}>
        {remindersSupported && (
          <Button
            title={settings.enabled ? 'Saati kaydet' : 'Bildirimi aç'}
            icon="bell"
            small
            busy={busy}
            disabled={settings.enabled && hour === settings.hour}
            onPress={() => save({ enabled: true, hour })}
          />
        )}
        {settings.enabled && <Button title="Kapat" kind="plain" small onPress={() => save({ enabled: false, hour })} />}
        {calendar && Platform.OS === 'web' && (
          <Button title="Takvimime ekle" icon="calendar" kind="soft" small onPress={() => downloadCalendar(calendar.courseName, hour, calendar.first, calendar.last)} />
        )}
      </View>
      {!remindersSupported && (
        <T s={13} c={colors.muted}>
          Bu tarayıcı bildirim desteklemiyor. iPhone'da önce Paylaş menüsünden “Ana Ekrana Ekle” de ve uygulamayı oradan aç.
        </T>
      )}
      {note && (
        <T s={14} c={tints.yesil.ink}>
          {note}
        </T>
      )}
      <ErrorNote text={error} />
    </Accordion>
  );
}
