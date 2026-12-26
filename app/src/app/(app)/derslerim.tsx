import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';

import { Icon } from '../../components/icon';
import { Accordion, Button, Card, Chip, ConfirmLink, ErrorNote, Loading, Page, T, styles } from '../../components/ui';
import { api } from '../../lib/api';
import { formatTurkishDate } from '../../lib/dates';
import { type ReminderSettings, loadReminderSettings, remindersSupported, saveReminderSettings, scheduleNextReminder } from '../../lib/reminders';
import { useSession } from '../../lib/session';
import { colors, tintAt, tints } from '../../lib/theme';
import type { Course, ExamType } from '../../lib/types';

export default function Derslerim() {
  const { session, isGuest, signOut } = useSession();
  const router = useRouter();
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [examType, setExamType] = useState<ExamType>('universite');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setCourses(await api.courses());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Dersler yüklenemedi.');
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
      scheduleNextReminder(); // bildirimdeki kart sayısını güncel tut
    }, [load]),
  );

  async function addCourse() {
    if (!name.trim()) return;
    setSaving(true);
    try {
      const c = await api.createCourse(name.trim(), examType);
      setAdding(false);
      setName('');
      router.push({ pathname: '/ders/[id]', params: { id: c.id } });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ders eklenemedi.');
    } finally {
      setSaving(false);
    }
  }

  const showForm = adding || courses?.length === 0;

  return (
    <Page
      maxWidth={960}
      header={
        <View style={styles.row}>
          <View style={{ flex: 1 }}>
            <T s={26} w="b">
              Derslerim
            </T>
            <T s={13} c={colors.muted} numberOfLines={1}>
              {isGuest ? 'Misafir hesabı' : session?.user.email}
            </T>
          </View>
          {isGuest ? (
            <ConfirmLink label="Çıkış" question="Misafir hesabına geri dönemezsin." confirm="Yine de çık" onConfirm={signOut} />
          ) : (
            <Button title="Çıkış" kind="plain" small onPress={signOut} />
          )}
        </View>
      }
    >
      <ErrorNote text={error} />
      {!courses && !error && <Loading />}

      {showForm && (
        <Card tint="mor" style={{ gap: 12 }}>
          <T s={18} w="b">
            {courses?.length === 0 ? 'Hangi derse çalışıyorsun?' : 'Yeni ders'}
          </T>
          <TextInput
            style={styles.input}
            placeholder="Ders adı (ör. Yapay Zeka, Biyoloji)"
            placeholderTextColor={colors.muted}
            value={name}
            onChangeText={setName}
            onSubmitEditing={addCourse}
            autoFocus
          />
          <View style={styles.wrap}>
            <Chip label="Üniversite (4 şık)" active={examType === 'universite'} onPress={() => setExamType('universite')} />
            <Chip label="YKS (5 şık)" active={examType === 'yks'} onPress={() => setExamType('yks')} />
          </View>
          <View style={styles.wrap}>
            <Button title="Dersi oluştur" onPress={addCourse} disabled={!name.trim()} busy={saving} />
            {adding && <Button title="Vazgeç" kind="plain" onPress={() => setAdding(false)} />}
          </View>
        </Card>
      )}

      <View style={[styles.wrap, { gap: 14 }]}>
        {courses?.map((c, i) => {
          const t = tints[tintAt(i)];
          return (
            <Pressable
              key={c.id}
              accessibilityRole="link"
              onPress={() => router.push({ pathname: '/ders/[id]', params: { id: c.id } })}
              style={({ pressed }) => [
                styles.card,
                { backgroundColor: t.bg, borderColor: t.line, flexGrow: 1, flexBasis: 260, maxWidth: 470, minHeight: 124, justifyContent: 'space-between', opacity: pressed ? 0.8 : 1 },
              ]}
            >
              <T s={18} w="b" c={t.ink} numberOfLines={2}>
                {c.name}
              </T>
              <T s={13} c={colors.muted}>
                {c.exam_type === 'yks' ? 'YKS' : 'Üniversite'} · {c.document_count ?? 0} kaynak
                {c.exam_date ? ` · Sınav ${formatTurkishDate(c.exam_date)}` : ''}
              </T>
            </Pressable>
          );
        })}
        {!!courses?.length && !adding && (
          <Pressable
            accessibilityRole="button"
            onPress={() => setAdding(true)}
            style={[styles.card, { borderStyle: 'dashed', borderColor: tints.mor.fill, flexGrow: 1, flexBasis: 260, maxWidth: 470, minHeight: 124, alignItems: 'center', justifyContent: 'center' }]}
          >
            <Icon name="plus" />
            <T w="m" c={colors.primary}>
              Yeni ders
            </T>
          </Pressable>
        )}
      </View>
      {!!courses?.length && remindersSupported && <Reminder />}
    </Page>
  );
}

const HOURS = [9, 13, 19, 21];

function Reminder() {
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    loadReminderSettings().then(setSettings);
  }, []);

  async function update(next: ReminderSettings) {
    setSettings(next);
    setNote(null);
    const ok = await saveReminderSettings(next);
    if (!ok) {
      setSettings({ ...next, enabled: false });
      setNote('Bildirim izni verilmedi. Telefonun ayarlarından bu uygulamaya bildirim izni verebilirsin.');
      return;
    }
    if (next.enabled) {
      const r = await scheduleNextReminder();
      if (r) setNote(r.total ? `Sonraki hatırlatma: ${r.total} kart için saat ${next.hour}:00.` : 'Şu an o saatte bekleyecek kart yok; kart olduğunda hatırlatırım.');
    }
  }

  if (!settings) return null;
  return (
    <Accordion title="Tekrar hatırlatması" subtitle={settings.enabled ? `Her gün ${settings.hour}:00` : 'Kapalı'}>
      <T s={14} c={colors.muted}>
        Tekrar zamanı gelen flashcard'lar için seçtiğin saatte telefonuna bildirim gelir.
      </T>
      <View style={styles.wrap}>
        <Chip label="Kapalı" active={!settings.enabled} onPress={() => update({ ...settings, enabled: false })} />
        {HOURS.map((h) => (
          <Chip key={h} label={`${h}:00`} active={settings.enabled && settings.hour === h} onPress={() => update({ enabled: true, hour: h })} />
        ))}
      </View>
      {note && (
        <T s={14} c={colors.muted}>
          {note}
        </T>
      )}
    </Accordion>
  );
}
