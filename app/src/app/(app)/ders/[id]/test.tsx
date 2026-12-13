import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { colors } from '../../../../lib/theme';
import type { CourseDetail, QuizMode, QuizSummary, TopicProgress } from '../../../../lib/types';

const COUNTS = [5, 10, 20];

function Chip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      style={{
        paddingVertical: 8,
        paddingHorizontal: 12,
        borderRadius: 999,
        borderWidth: 1,
        borderColor: active ? colors.primary : colors.border,
        backgroundColor: active ? colors.primary : colors.card,
      }}
    >
      <Text style={{ color: active ? '#fff' : colors.text, fontSize: 14 }}>{label}</Text>
    </Pressable>
  );
}

export default function TestBaslat() {
  const { id, topics: preset, weak } = useLocalSearchParams<{ id: string; topics?: string; weak?: string }>();
  const router = useRouter();
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [history, setHistory] = useState<QuizSummary[]>([]);
  const [mode, setMode] = useState<QuizMode>('calisma');
  const [count, setCount] = useState(10);
  const [selected, setSelected] = useState<string[]>(preset ? preset.split(',') : []);
  const [weakTopics, setWeakTopics] = useState<TopicProgress[]>([]);
  const [focusWeak, setFocusWeak] = useState(weak === '1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.course(id).then(setCourse).catch((e) => setError(e.message));
    api.quizzes(id).then(setHistory).catch(() => {});
    api.progress(id).then((p) => setWeakTopics(p.weak)).catch(() => {});
  }, [id]);

  function toggle(topicId: string) {
    setSelected((s) => (s.includes(topicId) ? s.filter((x) => x !== topicId) : [...s, topicId]));
  }

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const quiz = await api.createQuiz(id, {
        count,
        mode,
        topic_ids: selected.length ? selected : undefined,
        focus_weak: focusWeak && weakTopics.length > 0,
      });
      router.replace({ pathname: '/test/[quizId]', params: { quizId: quiz.id } });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Test oluşturulamadı.');
      setBusy(false);
    }
  }

  const options = course?.exam_type === 'yks' ? 5 : 4;

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ {course?.name ?? 'Ders'}</Text>
      </Pressable>
      <Text style={styles.h1}>Test çöz</Text>
      <Text style={styles.muted}>Sorular yüklediğin materyalden üretilir, {options} şıklıdır.</Text>

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        <Card>
          <Text style={styles.h2}>Mod</Text>
          <Pressable onPress={() => setMode('calisma')} style={modeBox(mode === 'calisma')}>
            <Text style={styles.body}>Çalışma modu</Text>
            <Text style={styles.muted}>Her sorudan sonra doğru cevabı ve açıklamasını hemen gör.</Text>
          </Pressable>
          <Pressable onPress={() => setMode('sinav')} style={modeBox(mode === 'sinav')}>
            <Text style={styles.body}>Sınav modu</Text>
            <Text style={styles.muted}>Tüm soruları çöz, sonuçları ve açıklamaları en sonda gör.</Text>
          </Pressable>
        </Card>

        <Card>
          <Text style={styles.h2}>Soru sayısı</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {COUNTS.map((c) => (
              <Chip key={c} label={`${c} soru`} active={count === c} onPress={() => setCount(c)} />
            ))}
          </View>
        </Card>

        <Card>
          <Text style={styles.h2}>Konular</Text>
          <Text style={styles.muted}>Seçmezsen sorular tüm konulara dağıtılır.</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {course?.topics.map((t) => (
              <Chip key={t.id} label={t.title} active={selected.includes(t.id)} onPress={() => toggle(t.id)} />
            ))}
          </View>
        </Card>

        {weakTopics.length > 0 && (
          <Card>
            <Text style={styles.h2}>Zayıf konular</Text>
            <Text style={styles.muted}>
              Başarın %60'ın altında: {weakTopics.map((t) => `${t.title} (%${t.accuracy})`).join(', ')}
            </Text>
            <View style={{ flexDirection: 'row' }}>
              <Chip
                label={focusWeak ? '✓ Soruların yarısı zayıf konulardan' : 'Soruların yarısı zayıf konulardan gelsin'}
                active={focusWeak}
                onPress={() => setFocusWeak(!focusWeak)}
              />
            </View>
          </Card>
        )}

        {error && <Text style={styles.error}>{error}</Text>}
        <Button title="Testi başlat" onPress={start} busy={busy} disabled={!course} />
        {busy && <Text style={[styles.muted, { textAlign: 'center' }]}>Sorular hazırlanıyor, bu 10-40 saniye sürebilir…</Text>}

        {history.length > 0 && (
          <Card>
            <Text style={styles.h2}>Önceki testler</Text>
            {history.map((h) => (
              <Pressable
                key={h.id}
                onPress={() => router.push({ pathname: '/test/[quizId]', params: { quizId: h.id } })}
                style={{ paddingVertical: 8, borderTopWidth: 1, borderTopColor: colors.border }}
              >
                <View style={styles.row}>
                  <Text style={styles.body}>
                    {new Date(h.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}
                    {' · '}
                    {h.mode === 'sinav' ? 'Sınav' : 'Çalışma'}
                  </Text>
                  <Text style={styles.muted}>{h.finished_at ? `${h.correct}/${h.total} doğru` : 'Devam et ›'}</Text>
                </View>
              </Pressable>
            ))}
          </Card>
        )}
      </ScrollView>
    </Screen>
  );
}

function modeBox(active: boolean) {
  return {
    padding: 12,
    borderRadius: 8,
    borderWidth: active ? 2 : 1,
    borderColor: active ? colors.primary : colors.border,
    gap: 2,
  } as const;
}
