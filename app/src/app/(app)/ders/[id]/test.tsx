import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, View } from 'react-native';

import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Accordion, Button, Card, Chip, ErrorNote, Focus, Loading, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { message, useBack } from '../../../../lib/nav';
import { colors } from '../../../../lib/theme';
import type { CourseDetail, Difficulty, QuizMode, QuizSummary, TopicProgress } from '../../../../lib/types';

const COUNTS = [5, 10, 20];
const LEVELS: { id: Difficulty; label: string }[] = [
  { id: 'kolay', label: 'Kolay' },
  { id: 'orta', label: 'Orta' },
  { id: 'zor', label: 'Zor' },
];

export default function TestBaslat() {
  const { id, topics: preset, weak } = useLocalSearchParams<{ id: string; topics?: string; weak?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [history, setHistory] = useState<QuizSummary[]>([]);
  const [mode, setMode] = useState<QuizMode>('calisma');
  const [count, setCount] = useState(10);
  const [difficulty, setDifficulty] = useState<Difficulty>('orta');
  const [selected, setSelected] = useState<string[]>([]);
  const [weakTopics, setWeakTopics] = useState<TopicProgress[]>([]);
  const [focusWeak, setFocusWeak] = useState(weak === '1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .course(id)
      .then((c) => {
        setCourse(c);
        const all = c.topics.map((t) => t.id);
        const wanted = preset?.split(',').filter((t) => all.includes(t));
        setSelected(wanted?.length ? wanted : all);
      })
      .catch((e) => setError(e.message));
    api.quizzes(id).then(setHistory).catch(() => {});
    api.progress(id).then((p) => setWeakTopics(p.weak)).catch(() => {});
  }, [id, preset]);

  const groups = useMemo(() => (course ? groupBySource(course) : []), [course]);
  const all = course?.topics.length ?? 0;
  const sources = groups.filter((g) => g.topics.some((t) => selected.includes(t.id))).length;

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const quiz = await api.createQuiz(id, {
        count,
        mode,
        difficulty,
        topic_ids: selected.length === all ? undefined : selected,
        focus_weak: focusWeak && weakTopics.length > 0,
      });
      router.replace({ pathname: '/test/[quizId]', params: { quizId: quiz.id } });
    } catch (e) {
      setError(message(e, 'Test oluşturulamadı.'));
      setBusy(false);
    }
  }

  return (
    <Focus
      title="Yeni test"
      onClose={back}
      footer={
        !busy && (
          <>
            <ErrorNote text={error} />
            <Button title={selected.length ? `${count} soruluk testi başlat` : 'En az bir konu seç'} onPress={start} disabled={!selected.length} />
          </>
        )
      }
    >
      {busy ? (
        <Loading text={`${count} soru hazırlanıyor. Kavramlar seçiliyor, sorular ve çeldiriciler yazılıyor; bu bir dakikaya kadar sürebilir.`} />
      ) : !course ? (
        !error && <Loading />
      ) : (
        <>
          <Card style={{ gap: 16 }}>
            <Row label="Mod">
              <Chip label="Çalışma" active={mode === 'calisma'} onPress={() => setMode('calisma')} tint="yesil" />
              <Chip label="Sınav" active={mode === 'sinav'} onPress={() => setMode('sinav')} tint="yesil" />
            </Row>
            <T s={13} c={colors.muted} style={{ marginTop: -8 }}>
              {mode === 'calisma' ? 'Her sorudan sonra cevabı ve açıklamayı görürsün.' : 'Sonuçları ve açıklamaları test bitince görürsün.'}
            </T>
            <Row label="Soru sayısı">
              {COUNTS.map((c) => (
                <Chip key={c} label={String(c)} active={count === c} onPress={() => setCount(c)} tint="mavi" />
              ))}
            </Row>
            <Row label="Zorluk">
              {LEVELS.map((l) => (
                <Chip key={l.id} label={l.label} active={difficulty === l.id} onPress={() => setDifficulty(l.id)} tint="pembe" />
              ))}
            </Row>
            {weakTopics.length > 0 && (
              <Row label="Zayıf konular">
                <Chip label="Soruların yarısı" active={focusWeak} onPress={() => setFocusWeak(true)} />
                <Chip label="Fark etmez" active={!focusWeak} onPress={() => setFocusWeak(false)} />
              </Row>
            )}
          </Card>

          <Accordion title="Kaynaklar ve konular" subtitle={`${sources} kaynaktan ${selected.length}/${all} konu seçili`} initial={!!preset}>
            <TopicPicker groups={groups} selected={selected} onChange={setSelected} />
          </Accordion>

          {history.length > 0 && (
            <Accordion title="Önceki testler" subtitle={`${history.length} test`}>
              {history.map((h) => (
                <Pressable key={h.id} accessibilityRole="link" onPress={() => router.push({ pathname: '/test/[quizId]', params: { quizId: h.id } })} style={styles.row}>
                  <T s={14} style={{ flex: 1 }}>
                    {new Date(h.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}
                    {h.mode === 'sinav' ? ' · Sınav' : ' · Çalışma'}
                  </T>
                  <T s={14} w="m" c={colors.primary}>
                    {h.finished_at ? `${h.correct}/${h.total}` : 'Devam et'}
                  </T>
                </Pressable>
              ))}
            </Accordion>
          )}
        </>
      )}
    </Focus>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
      <T w="m" style={{ width: 112 }}>
        {label}
      </T>
      <View style={styles.wrap}>{children}</View>
    </View>
  );
}
