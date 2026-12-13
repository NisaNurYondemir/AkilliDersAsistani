import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from 'react-native';

import { Button, Card, Chip, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { addDays, formatTurkishDate, longDate, parseTurkishDate, toISODate } from '../../../../lib/dates';
import { colors } from '../../../../lib/theme';
import { type PlanDay, type StudyPlan, levelColor, levelLabel } from '../../../../lib/types';

const QUICK = [
  { label: '1 hafta sonra', days: 7 },
  { label: '2 hafta sonra', days: 14 },
  { label: '1 ay sonra', days: 30 },
];

export default function Takvim() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [plan, setPlan] = useState<StudyPlan | null>(null);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const p = await api.plan(id);
      setPlan(p);
      setEditing(!p.exam_date);
      setText(p.exam_date ? formatTurkishDate(p.exam_date) : '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Plan yüklenemedi.');
    }
  }, [id]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  async function save(iso: string | null) {
    setError(null);
    if (iso && iso <= toISODate(new Date())) {
      setError('Sınav tarihi bugünden sonra olmalı.');
      return;
    }
    setSaving(true);
    try {
      await api.setExamDate(id, iso);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Kaydedilemedi.');
    } finally {
      setSaving(false);
    }
  }

  function saveTyped() {
    const iso = parseTurkishDate(text);
    if (!iso) {
      setError('Tarihi GG.AA.YYYY biçiminde yazın, ör. 15.01.2027');
      return;
    }
    save(iso);
  }

  const today = plan?.days.find((d) => d.is_today);

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Ders</Text>
      </Pressable>
      <Text style={styles.h1}>Çalışma takvimi</Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {!plan && !error && <ActivityIndicator color={colors.primary} />}

      {plan && (
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
          <Card>
            {plan.exam_date && !editing ? (
              <View style={styles.row}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.h2}>Sınava {plan.days_left} gün</Text>
                  <Text style={styles.muted}>Sınav: {longDate(plan.exam_date)}</Text>
                </View>
                <Pressable onPress={() => setEditing(true)}>
                  <Text style={{ color: colors.primary, fontSize: 14 }}>Değiştir</Text>
                </Pressable>
              </View>
            ) : (
              <>
                <Text style={styles.h2}>Sınav ne zaman?</Text>
                <Text style={styles.muted}>
                  Sınav tarihine göre her gün hangi konulara ve kaç karta çalışacağını planlarım. Zayıf konular daha sık gelir.
                </Text>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {QUICK.map((q) => (
                    <Chip key={q.days} label={q.label} active={false} onPress={() => save(toISODate(addDays(new Date(), q.days)))} />
                  ))}
                </View>
                <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
                  <TextInput
                    style={[styles.input, { flex: 1 }]}
                    placeholder="GG.AA.YYYY"
                    value={text}
                    onChangeText={setText}
                    keyboardType="numbers-and-punctuation"
                    onSubmitEditing={saveTyped}
                  />
                  <Button title="Kaydet" onPress={saveTyped} busy={saving} />
                </View>
                {plan.exam_date && (
                  <View style={{ flexDirection: 'row', gap: 16 }}>
                    <Pressable onPress={() => setEditing(false)}>
                      <Text style={{ color: colors.muted, fontSize: 14 }}>Vazgeç</Text>
                    </Pressable>
                    <Pressable onPress={() => save(null)}>
                      <Text style={{ color: colors.danger, fontSize: 14 }}>Sınav tarihini kaldır</Text>
                    </Pressable>
                  </View>
                )}
              </>
            )}
          </Card>

          {plan.exam_date && plan.days.length === 0 && (
            <Card>
              <Text style={styles.body}>Plan için önce derse dosya yükleyin; konular çıkınca günlük plan hazırlanır.</Text>
            </Card>
          )}

          {today && (
            <Card style={{ borderColor: colors.primary, borderWidth: 2 }}>
              <Text style={styles.muted}>Bugün</Text>
              <DayBody day={today} />
              <View style={{ gap: 8 }}>
                {today.topics.length > 0 && (
                  <Button
                    title="Bugünün konularından test çöz"
                    onPress={() =>
                      router.push({ pathname: '/ders/[id]/test', params: { id, topics: today.topics.map((t) => t.id).join(',') } })
                    }
                  />
                )}
                {today.cards_due > 0 && (
                  <Button
                    title={`${today.cards_due} kartı tekrar et`}
                    kind="secondary"
                    onPress={() => router.push({ pathname: '/ders/[id]/kartlar', params: { id } })}
                  />
                )}
                {today.topics.length > 0 && (
                  <Button
                    title="Açık uçlu soru çöz"
                    kind="secondary"
                    onPress={() =>
                      router.push({ pathname: '/ders/[id]/acik', params: { id, topics: today.topics.map((t) => t.id).join(',') } })
                    }
                  />
                )}
              </View>
            </Card>
          )}

          {plan.days
            .filter((d) => !d.is_today)
            .map((d) => (
              <Card key={d.date}>
                <Text style={styles.muted}>{longDate(d.date)}</Text>
                <DayBody day={d} />
              </Card>
            ))}
        </ScrollView>
      )}
    </Screen>
  );
}

function DayBody({ day }: { day: PlanDay }) {
  return (
    <View style={{ gap: 6 }}>
      {day.review_day && <Text style={[styles.body, { fontWeight: '600' }]}>Genel tekrar günü: zayıf ve orta konuların üzerinden geç.</Text>}
      {day.topics.map((t) => (
        <View key={t.id} style={styles.row}>
          <Text style={[styles.body, { flex: 1 }]}>• {t.title}</Text>
          {t.level ? (
            <Text style={{ color: levelColor[t.level], fontSize: 13, fontWeight: '600' }}>{levelLabel[t.level]}</Text>
          ) : (
            <Text style={{ color: colors.muted, fontSize: 13 }}>Henüz çözülmedi</Text>
          )}
        </View>
      ))}
      <Text style={styles.muted}>{day.cards_due > 0 ? `${day.cards_due} flashcard tekrarı` : 'Bu gün için bekleyen kart yok'}</Text>
    </View>
  );
}
