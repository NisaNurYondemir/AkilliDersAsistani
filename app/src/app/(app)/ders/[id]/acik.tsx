import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';

import { Preparing } from '../../../../components/jobs';
import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Accordion, Button, Card, ErrorNote, Focus, Ring, T, Tag, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { useJob } from '../../../../lib/jobs';
import { useBack } from '../../../../lib/nav';
import { type Tint, colors, tints } from '../../../../lib/theme';
import type { CourseDetail, OpenQuestion } from '../../../../lib/types';

const scoreTint = (s: number): Tint => (s >= 80 ? 'yesil' : s >= 60 ? 'mor' : 'pembe');

export default function AcikUclu() {
  const { id, topics: preset } = useLocalSearchParams<{ id: string; topics?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [current, setCurrent] = useState<OpenQuestion | null>(null);
  const [history, setHistory] = useState<OpenQuestion[]>([]);
  const [answer, setAnswer] = useState('');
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
    api
      .openQuestions(id)
      .then((list) => {
        setHistory(list);
        // Cevaplanmamış son soru varsa ona devam et.
        const open = list.find((q) => q.score === null);
        if (open) setCurrent(open);
      })
      .catch(() => {});
  }, [id, preset]);

  const groups = useMemo(() => (course ? groupBySource(course) : []), [course]);

  const job = useJob(id, 'acik', (j) =>
    api
      .openQuestion(j.result!.question_id!)
      .then((q) => {
        setCurrent(q);
        setAnswer('');
        setHistory((h) => [q, ...h.filter((x) => x.id !== q.id)]);
      })
      .catch((e) => setError(e.message)),
  );
  const newQuestion = () => job.run({ topic_ids: selected.length === course?.topics.length ? null : selected });

  async function submit() {
    if (!current || answer.trim().length < 3) return;
    setBusy(true);
    setError(null);
    try {
      const graded = await api.answerOpenQuestion(current.id, answer.trim());
      setCurrent(graded);
      setHistory((h) => h.map((x) => (x.id === graded.id ? graded : x)));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cevap puanlanamadı.');
    } finally {
      setBusy(false);
    }
  }

  const answered = current?.score != null;

  const past = history.filter((h) => h.score !== null && h.id !== current?.id);

  return (
    <Focus title="Açık uçlu soru" onClose={back}>
      <ErrorNote text={error ?? job.error} />
      {job.busy ? (
        <Preparing text="Soru hazırlanıyor." onLeave={back} />
      ) : (
        current && (
          <View style={{ gap: 14, paddingTop: 8 }}>
            {current.topic_title && (
              <T s={13} w="m" c={colors.primary}>
                {current.topic_title}
              </T>
            )}
            <T s={19} w="m" style={{ lineHeight: 28 }}>
              {current.question}
            </T>
            {answered ? (
              <Result q={current} onSource={(docId, page) => router.push({ pathname: '/kaynak/[docId]', params: { docId, page: String(page) } })} />
            ) : (
              <>
                <TextInput
                  style={[styles.input, { minHeight: 170, textAlignVertical: 'top', lineHeight: 24 }]}
                  multiline
                  placeholder="Kendi cümlelerinle yaz"
                  placeholderTextColor={colors.muted}
                  value={answer}
                  onChangeText={setAnswer}
                  editable={!busy}
                />
                <Button title={busy ? 'Puanlanıyor…' : 'Cevabı gönder'} onPress={submit} busy={busy} disabled={answer.trim().length < 3} />
              </>
            )}
          </View>
        )
      )}

      {(!current || answered) && !job.busy && (
        <Card tint="yesil" style={{ gap: 12 }}>
          {!current && <T>Cevabını kendi cümlelerinle yazarsın; puanını, doğru yazdıklarını ve eksiklerini görürsün.</T>}
          <Button title={current ? 'Yeni soru iste' : 'İlk soruyu iste'} tint="yesil" onPress={newQuestion} disabled={!selected.length} />
        </Card>
      )}
      {(!current || answered) && groups.length > 0 && (
        <Accordion title="Kaynaklar ve konular" subtitle={`${selected.length}/${course?.topics.length ?? 0} konu seçili`}>
          <TopicPicker groups={groups} selected={selected} onChange={setSelected} />
        </Accordion>
      )}
      {past.length > 0 && (!current || answered) && (
        <Accordion title="Önceki cevapların" subtitle={`${past.length} soru`}>
          {past.map((h) => (
            <Pressable key={h.id} accessibilityRole="button" onPress={() => setCurrent(h)} style={styles.row}>
              <T s={14} numberOfLines={2} style={{ flex: 1 }}>
                {h.question}
              </T>
              <Tag tint={scoreTint(h.score!)} label={String(h.score)} />
            </Pressable>
          ))}
        </Accordion>
      )}
    </Focus>
  );
}

function Result({ q, onSource }: { q: OpenQuestion; onSource: (docId: string, page: number) => void }) {
  const s = q.score ?? 0;
  return (
    <View style={{ gap: 12 }}>
      <Card style={[styles.row, { gap: 16 }]}>
        <Ring pct={s} size={92} />
        <View style={{ flex: 1, gap: 4 }}>
          {!!q.feedback && <T>{q.feedback}</T>}
          <T s={13} c={colors.muted}>
            {s >= 60 ? 'Konu başarına doğru olarak sayıldı.' : 'Bu konunun kartları yarınki tekrarına eklendi.'}
          </T>
        </View>
      </Card>
      {!!q.covered?.length && <Points title="Doğru yazdıkların" tint="yesil" items={q.covered} />}
      {!!q.missing?.length && <Points title="Eksik ya da hatalı" tint="pembe" items={q.missing} />}
      <Accordion title="Örnek cevap">
        <T style={{ lineHeight: 23 }}>{q.reference}</T>
        {q.source && (
          <Pressable accessibilityRole="link" onPress={() => onSource(q.source!.document_id, q.source!.page)}>
            <T s={13} w="m" c={tints.mavi.ink}>
              {q.source.file_name}, s. {q.source.page}
            </T>
          </Pressable>
        )}
      </Accordion>
      <Accordion title="Senin cevabın">
        <T style={{ lineHeight: 23 }}>{q.answer}</T>
      </Accordion>
    </View>
  );
}

function Points({ title, tint, items }: { title: string; tint: Tint; items: string[] }) {
  return (
    <Card tint={tint} style={{ gap: 4 }}>
      <T w="m" c={tints[tint].ink}>
        {title}
      </T>
      {items.map((x, i) => (
        <T key={i}>• {x}</T>
      ))}
    </Card>
  );
}
