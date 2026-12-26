import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Preparing } from '../../../../components/jobs';
import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Accordion, Button, Card, Choice, ErrorNote, Focus, Loading, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { useJob } from '../../../../lib/jobs';
import { useBack } from '../../../../lib/nav';
import { colors } from '../../../../lib/theme';
import type { CourseDetail, Difficulty, QuizMode, QuizSummary, TopicProgress } from '../../../../lib/types';

const COUNTS = [5, 10, 20];
const MODES: { id: QuizMode; label: string }[] = [
  { id: 'calisma', label: 'Çalışma' },
  { id: 'sinav', label: 'Sınav' },
];
const LEVELS: { id: Difficulty; label: string; hint: string }[] = [
  { id: 'karisik', label: 'Karışık', hint: 'Sorular kolaydan zora ilerler.' },
  { id: 'kolay', label: 'Kolay', hint: 'Temel kavramlar, tek adımda çözülür.' },
  { id: 'orta', label: 'Orta', hint: 'Kavramı yeni bir duruma uygularsın.' },
  { id: 'zor', label: 'Zor', hint: 'Birkaç adım ve kavram bir arada.' },
];

export default function TestBaslat() {
  const { id, topics: preset, weak } = useLocalSearchParams<{ id: string; topics?: string; weak?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [history, setHistory] = useState<QuizSummary[]>([]);
  const [mode, setMode] = useState<QuizMode>('calisma');
  const [count, setCount] = useState(10);
  const [difficulty, setDifficulty] = useState<Difficulty>('karisik');
  const [selected, setSelected] = useState<string[]>([]);
  const [weakTopics, setWeakTopics] = useState<TopicProgress[]>([]);
  const [focusWeak, setFocusWeak] = useState(weak === '1');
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

  const job = useJob(id, 'test', (j) => router.replace({ pathname: '/test/[quizId]', params: { quizId: j.result!.quiz_id! } }));
  const start = () =>
    job.run({
      count,
      mode,
      difficulty,
      topic_ids: selected.length === all ? null : selected,
      focus_weak: focusWeak && weakTopics.length > 0,
    });

  return (
    <Focus
      title="Yeni test"
      onClose={back}
      footer={
        !job.busy && (
          <>
            <ErrorNote text={error ?? job.error} />
            <Button title={selected.length ? `${count} soruluk testi başlat` : 'En az bir konu seç'} onPress={start} disabled={!selected.length} />
          </>
        )
      }
    >
      {job.busy ? (
        <Preparing text={`${count} soru hazırlanıyor. Bir dakikaya kadar sürebilir.`} onLeave={back} />
      ) : !course ? (
        !error && <Loading />
      ) : (
        <>
          <Card style={{ gap: 16 }}>
            <View style={{ gap: 6 }}>
              <Choice label="Zorluk" options={LEVELS} value={difficulty} onChange={setDifficulty} tint="pembe" />
              <T s={13} c={colors.muted}>
                {LEVELS.find((l) => l.id === difficulty)!.hint}
              </T>
            </View>
            <Choice label="Soru sayısı" options={COUNTS.map((c) => ({ id: c, label: String(c) }))} value={count} onChange={setCount} tint="mavi" />
            <View style={{ gap: 6 }}>
              <Choice label="Mod" options={MODES} value={mode} onChange={setMode} tint="yesil" />
              <T s={13} c={colors.muted}>
                {mode === 'calisma' ? 'Her sorudan sonra cevabı ve açıklamayı görürsün, ipucu alabilirsin.' : 'Sonuçları ve açıklamaları test bitince görürsün.'}
              </T>
            </View>
            {weakTopics.length > 0 && (
              <Choice
                label="Zayıf konular"
                options={[
                  { id: 1, label: 'Soruların yarısı' },
                  { id: 0, label: 'Fark etmez' },
                ]}
                value={focusWeak ? 1 : 0}
                onChange={(v) => setFocusWeak(v === 1)}
              />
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
                    {h.purpose === 'gun' ? ' · Günün testi' : h.purpose === 'tekrar' ? ' · Tekrar' : h.mode === 'sinav' ? ' · Sınav' : ' · Çalışma'}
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
