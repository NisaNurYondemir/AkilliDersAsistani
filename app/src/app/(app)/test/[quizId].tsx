import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { colors } from '../../../lib/theme';
import type { Quiz, QuizQuestion, QuizSource } from '../../../lib/types';

const LETTERS = 'ABCDE';
const GREEN = '#1E7D3A';

export default function TestEkrani() {
  const { quizId } = useLocalSearchParams<{ quizId: string }>();
  const router = useRouter();
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .quiz(quizId)
      .then((q) => {
        setQuiz(q);
        // Yarım kalan testte ilk boş soruya git.
        const firstOpen = q.questions.findIndex((x) => x.chosen_index === null && !x.flagged);
        setIndex(firstOpen === -1 ? 0 : firstOpen);
      })
      .catch((e) => setError(e.message));
  }, [quizId]);

  function replace(q: QuizQuestion) {
    setQuiz((z) => (z ? { ...z, questions: z.questions.map((x) => (x.id === q.id ? { ...x, ...q } : x)) } : z));
  }

  async function choose(q: QuizQuestion, i: number) {
    setError(null);
    replace({ ...q, chosen_index: i }); // sınav modunda anında işaretlensin
    try {
      replace(await api.answerQuestion(quizId, q.id, i));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cevap kaydedilemedi.');
    }
  }

  async function flag(q: QuizQuestion) {
    try {
      replace(await api.flagQuestion(quizId, q.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'İşaretlenemedi.');
    }
  }

  async function finish() {
    setBusy(true);
    try {
      setQuiz(await api.finishQuiz(quizId));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Test bitirilemedi.');
    } finally {
      setBusy(false);
    }
  }

  function openSource(s: QuizSource) {
    router.push({ pathname: '/kaynak/[docId]', params: { docId: s.document_id, page: String(s.page) } });
  }

  const back = () =>
    quiz ? router.replace({ pathname: '/ders/[id]', params: { id: quiz.course_id } }) : router.replace('/derslerim');

  if (!quiz) {
    return (
      <Screen>
        {error ? <Text style={styles.error}>{error}</Text> : <ActivityIndicator color={colors.primary} />}
      </Screen>
    );
  }

  if (quiz.finished_at) {
    return <Results quiz={quiz} onBack={back} onSource={openSource} onRetry={(topics) =>
      router.replace({ pathname: '/ders/[id]/test', params: { id: quiz.course_id, topics: topics.join(',') } })
    } />;
  }

  const q = quiz.questions[index];
  const total = quiz.questions.length;
  const study = quiz.mode === 'calisma';
  const revealed = q.correct_index !== undefined;
  const last = index === total - 1;
  const blanks = quiz.questions.filter((x) => x.chosen_index === null && !x.flagged).length;

  return (
    <Screen>
      <View style={styles.row}>
        <Pressable onPress={back}>
          <Text style={{ color: colors.primary, fontSize: 15 }}>‹ {quiz.course_name}</Text>
        </Pressable>
        <Text style={styles.muted}>{study ? 'Çalışma modu' : 'Sınav modu'}</Text>
      </View>

      {/* Soru numaraları */}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {quiz.questions.map((x, i) => (
          <Pressable
            key={x.id}
            onPress={() => setIndex(i)}
            style={{
              width: 30,
              height: 30,
              borderRadius: 6,
              alignItems: 'center',
              justifyContent: 'center',
              borderWidth: i === index ? 2 : 1,
              borderColor: i === index ? colors.primary : colors.border,
              backgroundColor: dotColor(x, study),
            }}
          >
            <Text style={{ fontSize: 12, color: dotColor(x, study) === colors.card ? colors.text : '#fff' }}>{i + 1}</Text>
          </Pressable>
        ))}
      </View>

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        <Card>
          <Text style={styles.muted}>
            Soru {index + 1}/{total}
            {q.topic_title ? ` · ${q.topic_title}` : ''}
          </Text>
          <Text style={[styles.body, { fontSize: 17, lineHeight: 24 }]}>{q.stem}</Text>
          <View style={{ gap: 8, marginTop: 4 }}>
            {q.options.map((o, i) => (
              <Option
                key={i}
                letter={LETTERS[i]}
                text={o}
                state={optionState(q, i, study)}
                disabled={q.flagged || (study && q.chosen_index !== null)}
                onPress={() => choose(q, i)}
              />
            ))}
          </View>

          {q.flagged && <Text style={styles.muted}>Bu soruyu hatalı olarak işaretledin; puana ve konu takibine sayılmayacak.</Text>}
          {study && revealed && !q.flagged && (
            <Text style={{ fontWeight: '600', color: q.chosen_index === q.correct_index ? GREEN : colors.danger }}>
              {q.chosen_index === q.correct_index ? 'Doğru!' : `Yanlış. Doğru cevap ${LETTERS[q.correct_index!]}.`}
            </Text>
          )}
          {revealed && <Explanation q={q} onSource={openSource} />}
          {!q.flagged && (
            <Pressable onPress={() => flag(q)}>
              <Text style={{ color: colors.muted, fontSize: 13, textDecorationLine: 'underline' }}>Bu soru hatalı</Text>
            </Pressable>
          )}
        </Card>

        {error && <Text style={styles.error}>{error}</Text>}

        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}>
            <Button title="‹ Önceki" kind="secondary" onPress={() => setIndex(index - 1)} disabled={index === 0} />
          </View>
          <View style={{ flex: 1 }}>
            {last ? (
              <Button title="Testi bitir" onPress={finish} busy={busy} />
            ) : (
              <Button title="Sonraki ›" onPress={() => setIndex(index + 1)} />
            )}
          </View>
        </View>
        {!last && (
          <Button title={blanks > 0 ? `Testi bitir (${blanks} boş soru)` : 'Testi bitir'} kind="secondary" onPress={finish} busy={busy} />
        )}
      </ScrollView>
    </Screen>
  );
}

type OptState = 'idle' | 'chosen' | 'correct' | 'wrong';

function optionState(q: QuizQuestion, i: number, study: boolean): OptState {
  const revealed = q.correct_index !== undefined && (study || q.flagged);
  if (revealed && i === q.correct_index) return 'correct';
  if (revealed && i === q.chosen_index) return 'wrong';
  if (i === q.chosen_index) return 'chosen';
  return 'idle';
}

function dotColor(q: QuizQuestion, study: boolean) {
  if (q.flagged) return colors.muted;
  if (q.chosen_index === null) return colors.card;
  if (study && q.correct_index !== undefined) return q.chosen_index === q.correct_index ? GREEN : colors.danger;
  return colors.primary;
}

function Option({ letter, text, state, disabled, onPress }: { letter: string; text: string; state: OptState; disabled?: boolean; onPress: () => void }) {
  const border = { idle: colors.border, chosen: colors.primary, correct: GREEN, wrong: colors.danger }[state];
  const bg = { idle: colors.card, chosen: '#EAF0FF', correct: '#E6F4EA', wrong: '#FBEAE8' }[state];
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={{ flexDirection: 'row', gap: 10, padding: 12, borderRadius: 8, borderWidth: state === 'idle' ? 1 : 2, borderColor: border, backgroundColor: bg }}
    >
      <Text style={{ fontWeight: '700', color: state === 'idle' ? colors.muted : border, width: 18 }}>{letter}</Text>
      <Text style={[styles.body, { flex: 1 }]}>{text}</Text>
    </Pressable>
  );
}

function Explanation({ q, onSource }: { q: QuizQuestion; onSource: (s: QuizSource) => void }) {
  return (
    <View style={{ gap: 6, padding: 12, borderRadius: 8, backgroundColor: colors.bg }}>
      {!!q.explanation && <Text style={styles.body}>{q.explanation}</Text>}
      {q.source && (
        <Pressable onPress={() => onSource(q.source!)}>
          <Text style={{ color: colors.primary, fontSize: 14 }}>
            Kaynak: {q.source.file_name}, sayfa {q.source.page} ›
          </Text>
        </Pressable>
      )}
    </View>
  );
}

function Results({
  quiz,
  onBack,
  onSource,
  onRetry,
}: {
  quiz: Quiz;
  onBack: () => void;
  onSource: (s: QuizSource) => void;
  onRetry: (topicIds: string[]) => void;
}) {
  const s = quiz.score!;
  const pct = s.total ? Math.round((100 * s.correct) / s.total) : 0;
  const missed = quiz.questions.filter((q) => !q.flagged && q.chosen_index !== q.correct_index);
  const weakTopics = [...new Set(missed.map((q) => q.topic_id).filter((t): t is string => !!t))];

  return (
    <Screen>
      <Pressable onPress={onBack}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ {quiz.course_name}</Text>
      </Pressable>
      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        <Card>
          <Text style={styles.h1}>%{pct}</Text>
          <Text style={styles.body}>
            {s.correct} doğru · {s.wrong} yanlış · {s.blank} boş
          </Text>
          {quiz.questions.length > s.total && (
            <Text style={styles.muted}>{quiz.questions.length - s.total} soru hatalı işaretlendiği için sayılmadı.</Text>
          )}
          {weakTopics.length > 0 && (
            <Button title="Yanlış yaptığım konulardan yeni test" onPress={() => onRetry(weakTopics)} />
          )}
          <Button title="Derse dön" kind="secondary" onPress={onBack} />
        </Card>

        {quiz.questions.map((q, i) => {
          const ok = q.chosen_index === q.correct_index;
          const mark = q.flagged ? '⚑' : q.chosen_index === null ? '–' : ok ? '✓' : '✗';
          const color = q.flagged || q.chosen_index === null ? colors.muted : ok ? GREEN : colors.danger;
          return (
            <Card key={q.id}>
              <View style={styles.row}>
                <Text style={styles.muted}>
                  Soru {i + 1}
                  {q.topic_title ? ` · ${q.topic_title}` : ''}
                </Text>
                <Text style={{ color, fontWeight: '700', fontSize: 16 }}>{mark}</Text>
              </View>
              <Text style={styles.body}>{q.stem}</Text>
              {q.options.map((o, j) => (
                <Text
                  key={j}
                  style={{
                    fontSize: 14,
                    color: j === q.correct_index ? GREEN : j === q.chosen_index ? colors.danger : colors.text,
                    fontWeight: j === q.correct_index || j === q.chosen_index ? '600' : '400',
                  }}
                >
                  {LETTERS[j]}) {o}
                  {j === q.chosen_index ? '  ← senin cevabın' : ''}
                </Text>
              ))}
              <Explanation q={q} onSource={onSource} />
            </Card>
          );
        })}
      </ScrollView>
    </Screen>
  );
}
