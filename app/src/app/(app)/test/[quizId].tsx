import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Icon } from '../../../components/icon';
import { Accordion, Button, Card, ErrorNote, Focus, Loading, Ring, T, Tag, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { colors, tints } from '../../../lib/theme';
import type { Quiz, QuizQuestion, QuizSource } from '../../../lib/types';

const LETTERS = 'ABCDE';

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

  async function hint(q: QuizQuestion) {
    try {
      replace(await api.hint(quizId, q.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'İpucu alınamadı.');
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

  const planned = !!quiz && quiz.purpose !== 'serbest';
  const back = () =>
    planned && quiz.day_id
      ? router.dismissTo({ pathname: '/ders/[id]/bugun', params: { id: quiz.course_id, day: quiz.day_id } })
      : backToCourse();
  const backToCourse = () => (quiz ? router.replace({ pathname: '/ders/[id]', params: { id: quiz.course_id } }) : router.replace('/derslerim'));

  if (!quiz) {
    return (
      <Focus title="Test" onClose={back}>
        {error ? <ErrorNote text={error} /> : <Loading />}
      </Focus>
    );
  }

  if (quiz.finished_at) {
    return (
      <Results
        quiz={quiz}
        onBack={back}
        onSource={openSource}
        onRetry={(topics) => router.replace({ pathname: '/ders/[id]/test', params: { id: quiz.course_id, topics: topics.join(',') } })}
      />
    );
  }

  const q = quiz.questions[index];
  const total = quiz.questions.length;
  const study = quiz.mode === 'calisma';
  const revealed = q.correct_index !== undefined;
  const last = index === total - 1;
  const blanks = quiz.questions.filter((x) => x.chosen_index === null && !x.flagged).length;

  return (
    <Focus
      title={{ serbest: study ? 'Çalışma modu' : 'Sınav modu', gun: 'Günün testi', tekrar: 'Tekrar testi' }[quiz.purpose]}
      right={
        <T w="m" c={colors.muted}>
          {index + 1}/{total}
        </T>
      }
      progress={(total - blanks) / total}
      onClose={back}
      footer={
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Button title="Önceki" kind="soft" onPress={() => setIndex(index - 1)} disabled={index === 0} />
          {last ? (
            <Button title={blanks > 0 ? (planned ? `${blanks} soru daha var` : `Bitir (${blanks} boş)`) : 'Testi bitir'} onPress={finish} busy={busy} disabled={planned && blanks > 0} style={{ flex: 1 }} />
          ) : (
            <Button title="Sonraki" onPress={() => setIndex(index + 1)} style={{ flex: 1 }} />
          )}
        </View>
      }
    >
      <View style={{ gap: 14, paddingTop: 8 }}>
        <View style={styles.row}>
          <T s={13} w="m" c={colors.primary} style={{ flex: 1 }}>
            {q.topic_title}
          </T>
          <Tag tint={difficultyTint[q.difficulty]} label={difficultyLabel[q.difficulty]} />
        </View>
        <T s={19} w="m" style={{ lineHeight: 28 }}>
          {q.stem}
        </T>
        <View style={{ gap: 10 }}>
          {q.options.map((o, i) => (
            <Option key={i} letter={LETTERS[i]} text={o} state={optionState(q, i, study)} disabled={q.flagged || (study && q.chosen_index !== null)} onPress={() => choose(q, i)} />
          ))}
        </View>
        {study && revealed && !q.flagged && (
          <T w="b" c={q.chosen_index === q.correct_index ? tints.yesil.ink : tints.pembe.ink}>
            {q.chosen_index === q.correct_index ? 'Doğru!' : `Doğru cevap ${LETTERS[q.correct_index!]}`}
          </T>
        )}
        {q.hint_used && q.hint && (
          <Card tint="mor" style={{ gap: 4 }}>
            <T w="m" c={tints.mor.ink}>
              İpucu
            </T>
            <T style={{ lineHeight: 23 }}>{q.hint}</T>
          </Card>
        )}
        {study && q.has_hint && !q.hint_used && q.chosen_index === null && !q.flagged && (
          <Button title="İpucu al" icon="spark" kind="soft" small onPress={() => hint(q)} style={{ alignSelf: 'flex-start' }} />
        )}
        {revealed && <Explanation q={q} onSource={openSource} />}
        <ErrorNote text={error} />
        {q.flagged ? (
          <T s={13} c={colors.muted}>
            Bu soruyu hatalı işaretledin; puana ve konu takibine sayılmayacak.
          </T>
        ) : (
          <Pressable accessibilityRole="button" onPress={() => flag(q)} hitSlop={8} style={{ flexDirection: 'row', gap: 6, alignItems: 'center', alignSelf: 'flex-start' }}>
            <Icon name="flag" size={13} color={colors.muted} />
            <T s={13} c={colors.muted}>
              Bu soru hatalı
            </T>
          </Pressable>
        )}
        <Accordion bare title="Sorular arasında geç" subtitle={blanks ? `${blanks} boş soru` : 'Hepsi cevaplandı'}>
          <View style={[styles.wrap, { gap: 6 }]}>
            {quiz.questions.map((x, i) => {
              const c = dotColor(x, study);
              return (
                <Pressable
                  key={x.id}
                  accessibilityRole="button"
                  accessibilityLabel={`Soru ${i + 1}`}
                  onPress={() => setIndex(i)}
                  style={{ width: 34, height: 34, borderRadius: 10, alignItems: 'center', justifyContent: 'center', borderWidth: i === index ? 2 : 1, borderColor: i === index ? tints.mor.ink : colors.border, backgroundColor: c }}
                >
                  <T s={13}>{i + 1}</T>
                </Pressable>
              );
            })}
          </View>
          {!planned && !last && blanks > 0 && <Button title={`Testi şimdi bitir (${blanks} boş)`} kind="soft" small onPress={finish} busy={busy} />}
        </Accordion>
      </View>
    </Focus>
  );
}

const difficultyLabel = { kolay: 'Kolay', orta: 'Orta', zor: 'Zor' };
const difficultyTint = { kolay: 'yesil', orta: 'mavi', zor: 'pembe' } as const;

type OptState = 'idle' | 'chosen' | 'correct' | 'wrong';

function optionState(q: QuizQuestion, i: number, study: boolean): OptState {
  const revealed = q.correct_index !== undefined && (study || q.flagged);
  if (revealed && i === q.correct_index) return 'correct';
  if (revealed && i === q.chosen_index) return 'wrong';
  if (i === q.chosen_index) return 'chosen';
  return 'idle';
}

function dotColor(q: QuizQuestion, study: boolean) {
  if (q.flagged) return colors.border;
  if (q.chosen_index === null) return colors.card;
  if (study && q.correct_index !== undefined) return q.chosen_index === q.correct_index ? tints.yesil.fill : tints.pembe.fill;
  return tints.mor.fill;
}

function Option({ letter, text, state, disabled, onPress }: { letter: string; text: string; state: OptState; disabled?: boolean; onPress: () => void }) {
  const t = { idle: null, chosen: tints.mor, correct: tints.yesil, wrong: tints.pembe }[state];
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: state === 'chosen', disabled }}
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => ({
        flexDirection: 'row',
        alignItems: 'center',
        gap: 12,
        padding: 14,
        borderRadius: 16,
        borderWidth: 1.5,
        borderColor: t ? t.fill : colors.border,
        backgroundColor: t ? t.bg : colors.card,
        opacity: pressed ? 0.8 : 1,
      })}
    >
      <View style={{ width: 28, height: 28, borderRadius: 9, alignItems: 'center', justifyContent: 'center', backgroundColor: t ? t.fill : colors.bg }}>
        {state === 'correct' ? <Icon name="check" size={16} color={tints.yesil.ink} /> : state === 'wrong' ? <Icon name="close" size={16} color={tints.pembe.ink} /> : <T s={14} w="m">{letter}</T>}
      </View>
      <T style={{ flex: 1, lineHeight: 23 }}>{text}</T>
    </Pressable>
  );
}

function Explanation({ q, onSource }: { q: QuizQuestion; onSource: (s: QuizSource) => void }) {
  return (
    <Card tint="mavi" style={{ gap: 8 }}>
      {!!q.explanation && <T style={{ lineHeight: 23 }}>{q.explanation}</T>}
      {q.source && (
        <Pressable accessibilityRole="link" onPress={() => onSource(q.source!)}>
          <T s={13} w="m" c={tints.mavi.ink}>
            Konunun geçtiği sayfa: {q.source.file_name}, s. {q.source.page}
          </T>
        </Pressable>
      )}
    </Card>
  );
}

function Results({ quiz, onBack, onSource, onRetry }: { quiz: Quiz; onBack: () => void; onSource: (s: QuizSource) => void; onRetry: (topicIds: string[]) => void }) {
  const s = quiz.score!;
  const pct = s.total ? Math.round((100 * s.correct) / s.total) : 0;
  const missed = quiz.questions.filter((q) => !q.flagged && q.chosen_index !== q.correct_index);
  const weakTopics = [...new Set(missed.map((q) => q.topic_id).filter((t): t is string => !!t))];

  return (
    <Focus title={`${quiz.course_name} · Sonuç`} onClose={onBack}>
      <Card style={{ alignItems: 'center', gap: 14, padding: 24 }}>
        <Ring pct={pct} size={150} label="başarı" />
        <View style={styles.wrap}>
          <Tag tint="yesil" label={`${s.correct} doğru`} />
          <Tag tint="pembe" label={`${s.wrong} yanlış`} />
          <Tag tint="mavi" label={`${s.blank} boş`} />
        </View>
        {quiz.questions.length > s.total && (
          <T s={13} c={colors.muted}>
            {quiz.questions.length - s.total} soru hatalı işaretlendiği için sayılmadı.
          </T>
        )}
        <View style={[styles.wrap, { justifyContent: 'center' }]}>
          {quiz.purpose !== 'serbest' && quiz.day_id ? (
            <Button title={quiz.purpose === 'tekrar' ? 'Günün çalışmasına geç' : 'Günü tamamla'} onPress={onBack} />
          ) : (
            <>
              {weakTopics.length > 0 && <Button title="Yanlış konulardan yeni test" onPress={() => onRetry(weakTopics)} />}
              <Button title="Derse dön" kind="soft" onPress={onBack} />
            </>
          )}
        </View>
      </Card>

      {quiz.questions.map((q, i) => {
        const ok = q.chosen_index === q.correct_index;
        const [tint, label] = q.flagged ? (['mavi', 'Sayılmadı'] as const) : q.chosen_index === null ? (['mavi', 'Boş'] as const) : ok ? (['yesil', 'Doğru'] as const) : (['pembe', 'Yanlış'] as const);
        return (
          <Accordion key={q.id} title={`${i + 1}. ${q.stem}`} subtitle={[q.topic_title, difficultyLabel[q.difficulty], q.hint_used && 'ipucu alındı'].filter(Boolean).join(' · ')} right={<Tag tint={tint} label={label} />}>
            {q.options.map((o, j) => (
              <T key={j} s={14} w={j === q.correct_index ? 'm' : 'n'} c={j === q.correct_index ? tints.yesil.ink : j === q.chosen_index ? tints.pembe.ink : colors.text}>
                {LETTERS[j]}) {o}
                {j === q.chosen_index ? ' (senin cevabın)' : ''}
              </T>
            ))}
            <Explanation q={q} onSource={onSource} />
          </Accordion>
        );
      })}
    </Focus>
  );
}
