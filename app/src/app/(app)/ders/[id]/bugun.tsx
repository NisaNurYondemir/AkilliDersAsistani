import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Icon } from '../../../../components/icon';
import { Preparing } from '../../../../components/jobs';
import { Button, Card, Choice, ErrorNote, Extra, Focus, Loading, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { longDate } from '../../../../lib/dates';
import { useJob } from '../../../../lib/jobs';
import { message, useBack } from '../../../../lib/nav';
import { colors, tints } from '../../../../lib/theme';
import { type CourseDetail, type DayPack, type DayView, LENGTHS, type Length, kindLabel } from '../../../../lib/types';

type Step = 'tekrar' | 'not' | 'test';
const stepLabel: Record<Step, string> = { tekrar: 'Önceki günün tekrarı', not: 'Çalışma notu', test: 'Günün testi' };

/** Planın bir günü: önceki yanlışların tekrarı, çalışma notu, günün testi. */
export default function Gun() {
  const { id, day: wanted } = useLocalSearchParams<{ id: string; day?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [view, setView] = useState<DayView | null>(null);
  const [empty, setEmpty] = useState<'plan' | 'bitti' | null>(null);
  const [length, setLength] = useState<Length | null>(null);
  const [step, setStep] = useState<Step | null>(null); // öğrenci elle geçtiyse
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [c, plan] = await Promise.all([api.course(id), api.plan(id)]);
      setCourse(c);
      const dayId = wanted ?? plan.current_day_id;
      if (!plan.settings || !dayId) return setEmpty(plan.settings ? 'bitti' : 'plan');
      setEmpty(null);
      setView(await api.planDay(id, dayId));
    } catch (e) {
      setError(message(e, 'Gün yüklenemedi.'));
    }
  }, [id, wanted]);

  useFocusEffect(
    useCallback(() => {
      setStep(null);
      load();
    }, [load]),
  );

  const dayId = view?.day.id;
  const job = useJob(id, 'gun', load, (j) => !dayId || j.params.day_id === dayId);

  if (!course || (!view && !empty)) {
    return (
      <Focus title="Günlük çalışma" onClose={back}>
        {error ? <ErrorNote text={error} /> : <Loading />}
      </Focus>
    );
  }
  if (empty || !view) {
    return (
      <Focus title="Günlük çalışma" onClose={back}>
        <Card tint="yesil" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
          <T s={18} w="b" style={{ textAlign: 'center' }}>
            {empty === 'bitti' ? 'Planındaki bütün günler tamam!' : 'Henüz bir planın yok'}
          </T>
          <Button title={empty === 'bitti' ? 'Planı aç' : 'Plan kur'} tint="yesil" onPress={() => router.replace({ pathname: '/ders/[id]/takvim', params: { id } })} />
        </Card>
      </Focus>
    );
  }

  const { day, pack } = view;
  const names = day.topic_ids.map((t) => course.topics.find((x) => x.id === t)?.title).filter(Boolean);
  const goTest = (quizId: string) => router.push({ pathname: '/test/[quizId]', params: { quizId } });
  const steps: Step[] = pack ? [...(pack.review ? (['tekrar'] as const) : []), ...(pack.note ? (['not'] as const) : []), 'test'] : [];
  const isDone = (s: Step) => (s === 'tekrar' ? !!pack?.review_done : s === 'not' ? !!pack?.read : !!pack?.quiz_done);
  const current = step ?? steps.find((s) => !isDone(s)) ?? null;

  async function read() {
    try {
      await api.markRead(id, day.id);
      setStep(null);
      await load();
      goTest(pack!.quiz_id);
    } catch (e) {
      setError(message(e, 'Kaydedilemedi.'));
    }
  }

  const footer =
    !pack || job.busy ? undefined : current === 'tekrar' && !pack.review_done ? (
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Button title="Bugün atla" kind="soft" onPress={() => setStep(pack.note ? 'not' : 'test')} />
        <Button title="Tekrar sorularına geç" onPress={() => goTest(pack.review_quiz_id!)} style={{ flex: 1 }} />
      </View>
    ) : current === 'not' ? (
      <Button title={pack.read ? 'Teste dön' : 'Okudum, teste geç'} icon="check" onPress={pack.read ? () => setStep(null) : read} />
    ) : undefined;

  return (
    <Focus
      title={`${view.number}. gün · ${kindLabel[day.kind]}`}
      right={
        <T s={13} c={colors.muted}>
          {day.date === view.today ? 'Bugün' : longDate(day.date)}
        </T>
      }
      progress={(view.number - (day.done ? 0 : 1)) / view.total}
      onClose={back}
      footer={footer}
      maxWidth={720}
    >
      <ErrorNote text={error ?? job.error} />
      {job.busy ? (
        <Preparing text="Notun ve testin hazırlanıyor. Bir dakikaya kadar sürebilir." onLeave={back} />
      ) : !pack ? (
        view.locked ? (
          <Card tint="mavi" style={{ gap: 12 }}>
            <T>Günler sırayla ilerler. Önce sıradaki günü bitir, sonra istersen aynı gün içinde buraya geçebilirsin.</T>
            <Button title="Sıradaki güne git" tint="mavi" onPress={() => router.setParams({ day: view.next_day_id! })} />
          </Card>
        ) : day.done ? (
          <Card tint="yesil">
            <T>Bu günü tamamlandı olarak işaretledin.</T>
          </Card>
        ) : (
          <Card style={{ gap: 14 }}>
            <T s={18} w="b">
              {day.date > view.today ? 'Önden ilerliyorsun' : 'Bugünün konuları'}
            </T>
            <View style={{ gap: 4 }}>
              {names.map((n) => (
                <T key={n}>• {n}</T>
              ))}
            </View>
            {day.kind === 'calisma' && <Choice label="Not uzunluğu" options={LENGTHS} value={length ?? view.note_length} onChange={setLength} />}
            <T s={14} c={colors.muted}>
              {day.kind === 'test' ? 'Sorular kolaydan zora ilerler. Test bitince gün tamamlanır.' : 'Önce notunu okursun, “Okudum” deyince günün testi gelir. Test bitince gün tamamlanır.'}
            </T>
            <Button
              title="Çalışmayı hazırla"
              icon="spark"
              onPress={async () => {
                if (length && length !== view.note_length) await api.setNoteLength(id, length).catch(() => {});
                job.run({ day_id: day.id });
              }}
            />
          </Card>
        )
      ) : (
        <>
          <Steps steps={steps} current={current} isDone={isDone} onPick={(s) => (isDone(s) || s === current) && setStep(s)} />
          {current === 'tekrar' ? (
            <Review pack={pack} onRepeat={() => goTest(pack.review_quiz_id!)} />
          ) : current === 'not' ? (
            <Note
              pack={pack}
              canResize={day.kind === 'calisma'}
              onLength={(l) => job.run({ day_id: day.id, length: l })}
              onSource={(docId, page) => router.push({ pathname: '/kaynak/[docId]', params: { docId, page: String(page) } })}
            />
          ) : pack.quiz_done ? (
            <Card tint="yesil" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
              <T s={20} w="b">
                {view.number}. gün tamam!
              </T>
              <T c={colors.muted} style={{ textAlign: 'center' }}>
                Yanlış yaptığın ya da ipucu aldığın soruların konuları sonraki çalışma gününün başında tekrar gelir.
              </T>
              <View style={[styles.wrap, { justifyContent: 'center' }]}>
                {view.next_day_id && <Button title="Sonraki güne önden geç" tint="yesil" onPress={() => router.setParams({ day: view.next_day_id! })} />}
                <Button title="Sonuçlarım" kind="soft" onPress={() => goTest(pack.quiz_id)} />
              </View>
            </Card>
          ) : (
            <Card tint="pembe" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
              <T s={18} w="b">
                Günün testi hazır
              </T>
              <T c={colors.muted} style={{ textAlign: 'center' }}>
                Sorular kolaydan zora ilerler. Takılırsan ipucu alabilirsin; o konu yarın yeniden karşına çıkar.
              </T>
              <Button title="Teste başla" tint="pembe" onPress={() => goTest(pack.quiz_id)} />
            </Card>
          )}
        </>
      )}
    </Focus>
  );
}

function Steps({ steps, current, isDone, onPick }: { steps: Step[]; current: Step | null; isDone: (s: Step) => boolean; onPick: (s: Step) => void }) {
  return (
    <View style={{ flexDirection: 'row', gap: 6 }}>
      {steps.map((s, i) => {
        const on = s === current;
        const done = isDone(s);
        const t = done ? tints.yesil : on ? tints.mor : { bg: colors.card, line: colors.border, ink: colors.muted };
        return (
          <Pressable
            key={s}
            accessibilityRole="button"
            accessibilityState={{ selected: on }}
            onPress={() => onPick(s)}
            style={{ flex: 1, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', backgroundColor: t.bg, borderWidth: 1, borderColor: on ? t.ink : t.line, borderRadius: 12, padding: 8 }}
          >
            {done && <Icon name="check" size={14} color={t.ink} width={3} />}
            <T s={13} w={on ? 'm' : 'n'} c={t.ink} style={{ textAlign: 'center', flexShrink: 1 }}>
              {done ? '' : `${i + 1}. `}
              {stepLabel[s]}
            </T>
          </Pressable>
        );
      })}
    </View>
  );
}

function Review({ pack, onRepeat }: { pack: DayPack; onRepeat: () => void }) {
  return (
    <>
      <T c={colors.muted}>Son testlerinde yanlış yaptığın ya da ipucu aldığın konuların özü. Okuyunca bu konulardan birkaç soru gelir.</T>
      {pack.review!.map((r) => (
        <Card key={r.topic_id} tint="mor" style={{ gap: 6 }}>
          <T w="b" c={tints.mor.ink}>
            {r.title}
          </T>
          <T style={{ lineHeight: 23 }}>{r.brief}</T>
        </Card>
      ))}
      {pack.review_done && <Button title="Tekrar sonuçlarım" kind="soft" onPress={onRepeat} />}
    </>
  );
}

function Note({ pack, canResize, onLength, onSource }: { pack: DayPack; canResize: boolean; onLength: (l: Length) => void; onSource: (docId: string, page: number) => void }) {
  return (
    <>
      {canResize && <Choice label="Not uzunluğu" options={LENGTHS} value={pack.length} onChange={(l) => l !== pack.length && onLength(l)} />}
      {pack.note!.map((n) => (
        <Card key={n.topic_id} style={{ gap: 10, padding: 18 }}>
          <T s={18} w="b">
            {n.title}
          </T>
          <T s={16} style={{ lineHeight: 26 }}>
            {n.text}
          </T>
          <Extra text={n.extra} />
          <Pressable accessibilityRole="link" onPress={() => onSource(n.document_id, n.page)} hitSlop={6} style={{ alignSelf: 'flex-start' }}>
            <T s={13} w="m" c={tints.mavi.ink}>
              Kaynağı aç, s. {n.page}
            </T>
          </Pressable>
        </Card>
      ))}
    </>
  );
}
