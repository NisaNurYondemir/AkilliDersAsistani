import { Link, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { FlatList, Pressable, Text, TextInput, View } from 'react-native';

import { Button, Card, Chip, Screen, styles } from '../../components/ui';
import { formatTurkishDate } from '../../lib/dates';
import { type ReminderSettings, loadReminderSettings, remindersSupported, saveReminderSettings, scheduleNextReminder } from '../../lib/reminders';
import { useSession } from '../../lib/session';
import { api } from '../../lib/api';
import { colors } from '../../lib/theme';
import type { Course, ExamType } from '../../lib/types';

export default function Derslerim() {
  const { session, signOut } = useSession();
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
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
    } finally {
      setLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
      scheduleNextReminder(); // bildirimdeki kart sayısını güncel tut
    }, [load]),
  );

  async function addCourse() {
    if (!session || !name.trim()) return;
    setSaving(true);
    try {
      await api.createCourse(name.trim(), examType);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ders eklenemedi.');
      return;
    } finally {
      setSaving(false);
    }
    setName('');
    setAdding(false);
    load();
  }

  return (
    <Screen>
      <View style={styles.row}>
        <Text style={styles.h1}>Derslerim</Text>
        <Pressable onPress={signOut}>
          <Text style={{ color: colors.primary, fontSize: 15 }}>Çıkış</Text>
        </Pressable>
      </View>

      {error && <Text style={styles.error}>{error}</Text>}

      {adding ? (
        <Card>
          <Text style={styles.h2}>Yeni ders</Text>
          <TextInput
            style={styles.input}
            placeholder="Ders adı (ör. Yapay Zeka, YKS Biyoloji)"
            value={name}
            onChangeText={setName}
            autoFocus
          />
          <Text style={styles.muted}>Sınav türü</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {(['universite', 'yks'] as ExamType[]).map((t) => (
              <Pressable
                key={t}
                onPress={() => setExamType(t)}
                style={{
                  flex: 1,
                  padding: 10,
                  borderRadius: 8,
                  borderWidth: 1,
                  borderColor: examType === t ? colors.primary : colors.border,
                  backgroundColor: examType === t ? '#EAF0FE' : colors.card,
                  alignItems: 'center',
                }}
              >
                <Text style={styles.body}>{t === 'universite' ? 'Üniversite (4 şık)' : 'YKS (5 şık)'}</Text>
              </Pressable>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <Button title="Vazgeç" kind="secondary" onPress={() => setAdding(false)} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title="Ekle" onPress={addCourse} disabled={!name.trim()} busy={saving} />
            </View>
          </View>
        </Card>
      ) : (
        <Button title="+ Yeni ders" onPress={() => setAdding(true)} />
      )}

      <FlatList
        data={courses}
        keyExtractor={(c) => c.id}
        contentContainerStyle={{ gap: 8 }}
        ListEmptyComponent={
          loading ? undefined : (
            <Text style={[styles.muted, { textAlign: 'center', marginTop: 24 }]}>
              Henüz ders yok. Bir ders ekleyip PDF veya slayt yükleyerek başla.
            </Text>
          )
        }
        ListFooterComponent={courses.length ? <ReminderCard /> : undefined}
        renderItem={({ item }) => {
          const count = item.document_count ?? 0;
          return (
            <Link href={{ pathname: '/ders/[id]', params: { id: item.id } }} asChild>
              <Pressable>
                <Card>
                  <Text style={styles.h2}>{item.name}</Text>
                  <Text style={styles.muted}>
                    {item.exam_type === 'yks' ? 'YKS' : 'Üniversite'} · {count} dosya
                    {item.exam_date ? ` · Sınav ${formatTurkishDate(item.exam_date)}` : ''}
                  </Text>
                </Card>
              </Pressable>
            </Link>
          );
        }}
      />
    </Screen>
  );
}

const HOURS = [9, 13, 19, 21];

function ReminderCard() {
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
    <Card style={{ marginTop: 8 }}>
      <View style={styles.row}>
        <Text style={styles.h2}>Tekrar hatırlatması</Text>
        {remindersSupported && (
          <Chip label={settings.enabled ? 'Açık' : 'Kapalı'} active={settings.enabled} onPress={() => update({ ...settings, enabled: !settings.enabled })} />
        )}
      </View>
      {remindersSupported ? (
        <>
          <Text style={styles.muted}>Tekrar zamanı gelen flashcard'lar için her gün seçtiğin saatte telefonuna bildirim gelir.</Text>
          {settings.enabled && (
            <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
              {HOURS.map((h) => (
                <Chip key={h} label={`${h}:00`} active={settings.hour === h} onPress={() => update({ ...settings, hour: h })} />
              ))}
            </View>
          )}
          {note && <Text style={styles.muted}>{note}</Text>}
        </>
      ) : (
        <Text style={styles.muted}>Hatırlatmalar telefon uygulamasında çalışır (Android ve iOS).</Text>
      )}
    </Card>
  );
}
