import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';

import { Button, Card, Chip, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { colors } from '../../../../lib/theme';
import type { CourseDetail, OpenQuestion } from '../../../../lib/types';

const GREEN = '#1E7D3A';
const ORANGE = '#B7791F';

function scoreColor(s: number) {
  return s >= 80 ? GREEN : s >= 60 ? ORANGE : colors.danger;
}

export default function AcikUclu() {
  const { id, topics: preset } = useLocalSearchParams<{ id: string; topics?: string }>();
  const router = useRouter();
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [selected, setSelected] = useState<string[]>(preset ? preset.split(',') : []);
  const [current, setCurrent] = useState<OpenQuestion | null>(null);
  const [history, setHistory] = useState<OpenQuestion[]>([]);
  const [answer, setAnswer] = useState('');
  const [busy, setBusy] = useState<'soru' | 'puan' | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.course(id).then(setCourse).catch((e) => setError(e.message));
    api
      .openQuestions(id)
      .then((list) => {
        setHistory(list);
        // Cevaplanmamış son soru varsa ona devam et.
        const open = list.find((q) => q.score === null);
        if (open) setCurrent(open);
      })
      .catch(() => {});
  }, [id]);

  function toggle(t: string) {
    setSelected((s) => (s.includes(t) ? s.filter((x) => x !== t) : [...s, t]));
  }

  async function newQuestion() {
    setBusy('soru');
    setError(null);
    try {
      const q = await api.newOpenQuestion(id, selected);
      setCurrent(q);
      setAnswer('');
      setHistory((h) => [q, ...h]);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Soru üretilemedi.');
    } finally {
      setBusy(null);
    }
  }

  async function submit() {
    if (!current || answer.trim().length < 3) return;
    setBusy('puan');
    setError(null);
    try {
      const graded = await api.answerOpenQuestion(current.id, answer.trim());
      setCurrent(graded);
      setHistory((h) => h.map((x) => (x.id === graded.id ? graded : x)));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cevap puanlanamadı.');
    } finally {
      setBusy(null);
    }
  }

  const answered = current?.score != null;

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ {course?.name ?? 'Ders'}</Text>
      </Pressable>
      <Text style={styles.h1}>Açık uçlu soru</Text>
      <Text style={styles.muted}>Cevabını kendi cümlelerinle yaz; yapay zeka materyale göre puanlar ve eksiklerini gösterir.</Text>

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }} keyboardShouldPersistTaps="handled">
        {current ? (
          <Card>
            <Text style={styles.muted}>{current.topic_title ?? 'Soru'}</Text>
            <Text style={[styles.body, { fontSize: 18, lineHeight: 26, fontWeight: '600' }]}>{current.question}</Text>
            {!answered ? (
              <>
                <TextInput
                  style={[styles.input, { minHeight: 140, textAlignVertical: 'top' }]}
                  multiline
                  placeholder="Cevabını buraya yaz…"
                  value={answer}
                  onChangeText={setAnswer}
                  editable={busy !== 'puan'}
                />
                <Button
                  title={busy === 'puan' ? 'Puanlanıyor…' : 'Cevabı gönder'}
                  onPress={submit}
                  busy={busy === 'puan'}
                  disabled={answer.trim().length < 3}
                />
              </>
            ) : (
              <Result q={current} onSource={(docId, page) => router.push({ pathname: '/kaynak/[docId]', params: { docId, page: String(page) } })} />
            )}
          </Card>
        ) : (
          <Card>
            <Text style={styles.body}>Konu seç (isteğe bağlı) ve yeni bir soru iste.</Text>
          </Card>
        )}

        {(!current || answered) && (
          <Card>
            <Text style={styles.h2}>Yeni soru</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {course?.topics.map((t) => (
                <Chip key={t.id} label={t.title} active={selected.includes(t.id)} onPress={() => toggle(t.id)} />
              ))}
            </View>
            <Button title={busy === 'soru' ? 'Soru hazırlanıyor…' : 'Yeni soru iste'} onPress={newQuestion} busy={busy === 'soru'} />
          </Card>
        )}
        {error && <Text style={styles.error}>{error}</Text>}

        {history.filter((h) => h.score !== null && h.id !== current?.id).length > 0 && (
          <Card>
            <Text style={styles.h2}>Önceki cevapların</Text>
            {history
              .filter((h) => h.score !== null && h.id !== current?.id)
              .map((h) => (
                <Pressable
                  key={h.id}
                  onPress={() => setCurrent(h)}
                  style={{ paddingVertical: 8, borderTopWidth: 1, borderTopColor: colors.border }}
                >
                  <View style={styles.row}>
                    <Text style={[styles.body, { flex: 1 }]} numberOfLines={2}>
                      {h.question}
                    </Text>
                    <Text style={{ color: scoreColor(h.score!), fontWeight: '700' }}>{h.score}</Text>
                  </View>
                </Pressable>
              ))}
          </Card>
        )}
      </ScrollView>
    </Screen>
  );
}

function Result({ q, onSource }: { q: OpenQuestion; onSource: (docId: string, page: number) => void }) {
  const s = q.score ?? 0;
  return (
    <View style={{ gap: 10 }}>
      <View style={{ padding: 12, borderRadius: 8, backgroundColor: colors.bg, gap: 4 }}>
        <Text style={styles.muted}>Senin cevabın</Text>
        <Text style={styles.body}>{q.answer}</Text>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8 }}>
        <Text style={{ fontSize: 40, fontWeight: '700', color: scoreColor(s) }}>{s}</Text>
        <Text style={styles.muted}>/ 100 {s >= 60 ? '· konu başarına doğru olarak sayıldı' : '· bu konunun kartları yarın tekrarına eklendi'}</Text>
      </View>
      {!!q.feedback && <Text style={styles.body}>{q.feedback}</Text>}
      {!!q.covered?.length && (
        <View style={{ gap: 4 }}>
          <Text style={[styles.body, { fontWeight: '600', color: GREEN }]}>Doğru yazdıkların</Text>
          {q.covered.map((c, i) => (
            <Text key={i} style={styles.body}>
              ✓ {c}
            </Text>
          ))}
        </View>
      )}
      {!!q.missing?.length && (
        <View style={{ gap: 4 }}>
          <Text style={[styles.body, { fontWeight: '600', color: colors.danger }]}>Eksik ya da hatalı</Text>
          {q.missing.map((c, i) => (
            <Text key={i} style={styles.body}>
              – {c}
            </Text>
          ))}
        </View>
      )}
      {!!q.reference && (
        <View style={{ padding: 12, borderRadius: 8, backgroundColor: '#EAF0FF', gap: 4 }}>
          <Text style={[styles.body, { fontWeight: '600' }]}>Örnek cevap</Text>
          <Text style={styles.body}>{q.reference}</Text>
          {q.source && (
            <Pressable onPress={() => onSource(q.source!.document_id, q.source!.page)}>
              <Text style={{ color: colors.primary, fontSize: 14 }}>
                Kaynak: {q.source.file_name}, sayfa {q.source.page} ›
              </Text>
            </Pressable>
          )}
        </View>
      )}
    </View>
  );
}
