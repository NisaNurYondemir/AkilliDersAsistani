import { useFocusEffect, useIsFocused, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';

import { Icon } from '../../../../components/icon';
import { PlanNotice } from '../../../../components/plan-notice';
import { Reminder } from '../../../../components/reminder';
import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Accordion, Button, Card, Chip, Choice, ErrorNote, Focus, IconButton, Loading, Stepper, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { addDays, formatTurkishDate, longDate, parseISODate, parseTurkishDate, shortDay, toISODate } from '../../../../lib/dates';
import { message, useBack } from '../../../../lib/nav';
import { colors, kindTint, tints } from '../../../../lib/theme';
import { type CourseDetail, LENGTHS, type Length, type PlanDay, type PlanKind, type StudyPlan, kindLabel } from '../../../../lib/types';

const MAX_DAYS = 180;
const AHEAD = 3; // sunucunun önceden hazırladığı gün sayısı (server/app/ahead.py)
const KINDS: PlanKind[] = ['calisma', 'test', 'tekrar', 'bos'];

export default function Takvim() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [plan, setPlan] = useState<StudyPlan | null>(null);
  const focused = useIsFocused();
  const [setup, setSetup] = useState(false);
  const [status, setStatus] = useState<SaveStatus>('kayitli');
  const edits = useRef(0);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [c, p] = await Promise.all([api.course(id), api.plan(id)]);
      setCourse(c);
      setPlan(p);
    } catch (e) {
      setError(message(e, 'Plan yüklenemedi.'));
    }
  }, [id]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  // Günler arkada hazırlanırken işaretleri güncellenir; sürekli sormamak için yalnız ilk dakikalarda.
  const next = plan?.days.filter((d) => !d.done && d.kind !== 'bos' && d.topic_ids.length).slice(0, AHEAD) ?? [];
  const waiting = next.some((d) => !d.id || !plan!.ready_day_ids.includes(d.id));
  useEffect(() => {
    if (!waiting || !focused || status === 'kaydediliyor') return;
    let left = 40;
    const timer = setInterval(async () => {
      if (--left <= 0) clearInterval(timer);
      const edit = edits.current;
      const p = await api.plan(id).catch(() => null);
      if (p && edit === edits.current) setPlan((old) => old && { ...old, ready_day_ids: p.ready_day_ids });
    }, 8000);
    return () => clearInterval(timer);
  }, [waiting, focused, status, id]);

  // Değişiklik önce ekranda görünür, sonra kaydedilir; kaydedilemezse sunucudaki hâle dönülür.
  async function save(days: PlanDay[]) {
    if (!plan) return;
    setError(null);
    setPlan({ ...plan, days });
    setStatus('kaydediliyor');
    const edit = ++edits.current;
    try {
      const saved = await api.savePlanDays(id, days);
      if (edit !== edits.current) return; // bu arada yeni bir değişiklik yapıldı, onun yanıtı geçerli
      setPlan(saved);
      setStatus('degisti');
    } catch (e) {
      setStatus('kayitli');
      setError(message(e, 'Değişiklik kaydedilemedi.'));
      load();
    }
  }

  async function saveLength(note_length: Length) {
    if (!plan?.settings) return;
    setStatus('kaydediliyor');
    setPlan({ ...plan, settings: { ...plan.settings, note_length } });
    try {
      await api.setNoteLength(id, note_length);
      setStatus('degisti');
    } catch (e) {
      setStatus('kayitli');
      setError(message(e, 'Not uzunluğu kaydedilemedi.'));
      load();
    }
  }

  async function saveExam(iso: string | null) {
    setError(null);
    try {
      await api.setExamDate(id, iso);
      await load();
    } catch (e) {
      setError(message(e, 'Sınav tarihi kaydedilemedi.'));
    }
  }

  const planning = !!plan && (setup || !plan.settings);
  return (
    <Focus title="Çalışma planı" onClose={planning && plan?.settings ? () => setSetup(false) : back} maxWidth={760}>
      <ErrorNote text={error} />
      {!plan || !course ? (
        !error && <Loading />
      ) : (
        <>
          <ExamDate plan={plan} onSave={saveExam} />
          {planning ? (
            course.topics.length ? (
              <Setup
                key={plan.exam_date ?? 'yok'}
                course={course}
                plan={plan}
                onCreated={(p) => {
                  setPlan(p);
                  setSetup(false);
                  setStatus('yeni');
                }}
              />
            ) : (
              <Card tint="mavi">
                <T>Plan için önce derse kaynak yükle; konular çıkınca plan kurulur.</T>
              </Card>
            )
          ) : (
            <PlanView
              key={plan.days[0]?.id}
              course={course}
              plan={plan}
              status={status}
              onChange={save}
              onLength={saveLength}
              onDismissNotice={() => {
                setPlan({ ...plan, notice: null });
                api.dismissPlanNotice(id).catch(() => {});
              }}
              onRestart={() => setSetup(true)}
            />
          )}
        </>
      )}
    </Focus>
  );
}

type SaveStatus = 'kayitli' | 'yeni' | 'kaydediliyor' | 'degisti';
const statusText: Record<SaveStatus, string> = {
  kayitli: 'Planın kayıtlı. Yaptığın değişiklikler kendiliğinden kaydedilir.',
  yeni: 'Planın kaydedildi. Değişiklik yaparsan o da kendiliğinden kaydedilir.',
  kaydediliyor: 'Kaydediliyor…',
  degisti: 'Değişikliğin kaydedildi.',
};

const daysUntil = (from: string, to: string) => Math.round((parseISODate(to).getTime() - parseISODate(from).getTime()) / 86_400_000);

function ExamDate({ plan, onSave }: { plan: StudyPlan; onSave: (iso: string | null) => Promise<void> }) {
  const [text, setText] = useState(plan.exam_date ? formatTurkishDate(plan.exam_date) : '');
  const [error, setError] = useState<string | null>(null);
  const left = plan.exam_date ? daysUntil(plan.today, plan.exam_date) : null;

  function save() {
    const iso = parseTurkishDate(text);
    if (!iso) return setError('Tarihi GG.AA.YYYY biçiminde yaz, ör. 15.01.2027');
    if (iso <= plan.today) return setError('Sınav tarihi bugünden sonra olmalı.');
    setError(null);
    onSave(iso);
  }

  return (
    <Accordion
      key={plan.exam_date ?? 'yok'}
      title={left === null ? 'Sınav tarihin belli mi?' : left > 0 ? `Sınava ${left} gün` : left === 0 ? 'Sınav bugün' : 'Sınav geçti'}
      subtitle={plan.exam_date ? longDate(plan.exam_date) : 'İsteğe bağlı'}
    >
      <View style={styles.row}>
        <TextInput
          accessibilityLabel="Sınav tarihi"
          style={[styles.input, { flex: 1, minWidth: 0 }]}
          placeholder="GG.AA.YYYY"
          placeholderTextColor={colors.muted}
          value={text}
          onChangeText={setText}
          onSubmitEditing={save}
        />
        <Button title="Kaydet" kind="soft" onPress={save} />
      </View>
      {plan.exam_date && <Button title="Tarihi kaldır" kind="plain" small onPress={() => onSave(null)} style={{ alignSelf: 'flex-start' }} />}
      <ErrorNote text={error} />
    </Accordion>
  );
}

// --- Plan kurma ---------------------------------------------------------------

function Setup({ course, plan, onCreated }: { course: CourseDetail; plan: StudyPlan; onCreated: (p: StudyPlan) => void }) {
  const left = plan.exam_date ? daysUntil(plan.today, plan.exam_date) : 0;
  const old = plan.settings;
  const [total, setTotal] = useState(left > 0 ? Math.min(left, MAX_DAYS) : old ? old.study_days + old.review_days : 14);
  const [review, setReview] = useState(Math.min(old?.review_days ?? Math.round(total * 0.28), total - 1));
  const [topicDays, setTopicDays] = useState(Math.min(old?.topic_days ?? Math.ceil((total - review) * 0.6), total - review));
  const [selected, setSelected] = useState(course.topics.map((t) => t.id));
  const [noteLength, setNoteLength] = useState<Length>(old?.note_length ?? 'orta');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const groups = useMemo(() => groupBySource(course), [course]);
  const study = total - review;

  // Bir sayı değişince diğerleri geçerli aralıkta kalsın.
  function change(nextTotal: number, nextReview: number, nextTopic: number) {
    const t = Math.max(1, Math.min(MAX_DAYS, nextTotal));
    const r = Math.max(0, Math.min(t - 1, nextReview));
    setTotal(t);
    setReview(r);
    setTopicDays(Math.max(1, Math.min(t - r, nextTopic)));
  }

  async function create() {
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.createPlan(course.id, { study_days: study, review_days: review, topic_days: topicDays, note_length: noteLength, topic_ids: selected }));
    } catch (e) {
      setError(message(e, 'Plan kurulamadı.'));
      setBusy(false);
    }
  }

  const perDay = Math.ceil(selected.length / topicDays);
  return (
    <>
      <Card style={{ gap: 18 }}>
        <Question text="Toplam kaç günün var?">
          <Stepper label="Toplam gün" value={total} min={1} max={MAX_DAYS} unit="gün" onChange={(n) => change(n, review, topicDays)} />
          <View style={styles.wrap}>
            {[7, 14, 21, 30].map((n) => (
              <Chip key={n} label={n === 30 ? '1 ay' : `${n / 7} hafta`} active={total === n} onPress={() => change(n, Math.round(n * 0.28), Math.ceil(n * 0.43))} />
            ))}
          </View>
        </Question>
        <Question text="Son kaç günü yalnız tekrara ayıralım?" hint={`Kalan ${study} gün konu çalışma ve test.`}>
          <Stepper label="Tekrar günü" value={review} min={0} max={total - 1} unit="gün" onChange={(n) => change(total, n, topicDays)} />
        </Question>
        <Question
          text="Konular kaç günde bitsin?"
          hint={`Günde en çok ${perDay} konu. ${study - topicDays ? `Sonraki ${study - topicDays} gün test.` : 'Ayrı test günü kalmıyor.'}`}
        >
          <Stepper label="Konu günü" value={topicDays} min={1} max={study} unit="gün" onChange={(n) => change(total, review, n)} />
        </Question>
        <Strip topic={topicDays} test={study - topicDays} review={review} />
        <Question text="Günlük çalışma notun ne kadar uzun olsun?" hint="Her gün o günün konularını anlatan bir not hazırlanır; okuyunca günün testi gelir.">
          <View style={styles.wrap}>
            {LENGTHS.map((l) => (
              <Chip key={l.id} label={l.label} active={noteLength === l.id} onPress={() => setNoteLength(l.id)} />
            ))}
          </View>
        </Question>
      </Card>
      <Accordion title="Plana girecek konular" subtitle={`${selected.length}/${course.topics.length} konu seçili`}>
        <TopicPicker groups={groups} selected={selected} onChange={setSelected} />
      </Accordion>
      {plan.settings && (
        <T s={13} c={colors.muted}>
          Yeni plan, elle yaptığın değişikliklerle birlikte eskisinin yerine geçer.
        </T>
      )}
      <ErrorNote text={error} />
      <Button title="Planı kur ve kaydet" icon="calendar" onPress={create} busy={busy} disabled={!selected.length} />
    </>
  );
}

function Question({ text, hint, children }: { text: string; hint?: string; children: React.ReactNode }) {
  return (
    <View style={{ gap: 8 }}>
      <T s={16} w="b">
        {text}
      </T>
      <View style={[styles.wrap, { alignItems: 'center', gap: 14 }]}>{children}</View>
      {hint && (
        <T s={13} c={colors.muted}>
          {hint}
        </T>
      )}
    </View>
  );
}

function Strip({ topic, test, review }: { topic: number; test: number; review: number }) {
  const parts = [
    { kind: 'calisma' as const, n: topic },
    { kind: 'test' as const, n: test },
    { kind: 'tekrar' as const, n: review },
  ].filter((p) => p.n > 0);
  return (
    <View style={{ flexDirection: 'row', gap: 4 }}>
      {parts.map((p) => {
        const t = tints[kindTint[p.kind]!];
        return (
          <View key={p.kind} style={{ flexGrow: p.n, flexShrink: 1, flexBasis: 64, minWidth: 0, backgroundColor: t.bg, borderRadius: 12, padding: 8, alignItems: 'center' }}>
            <T s={13} w="b" c={t.ink}>
              {p.n} gün
            </T>
            <T s={12} c={t.ink} numberOfLines={1}>
              {p.kind === 'calisma' ? 'Konular' : kindLabel[p.kind]}
            </T>
          </View>
        );
      })}
    </View>
  );
}

// --- Kurulu plan ----------------------------------------------------------------

type PlanViewProps = {
  course: CourseDetail;
  plan: StudyPlan;
  status: SaveStatus;
  onChange: (days: PlanDay[]) => void;
  onLength: (l: Length) => void;
  onDismissNotice: () => void;
  onRestart: () => void;
};

function PlanView({ course, plan, status, onChange, onLength, onDismissNotice, onRestart }: PlanViewProps) {
  const router = useRouter();
  const { days, today } = plan;
  const [picked, setPicked] = useState(() => (days.find((d) => d.date === today) ?? days[0]).date);
  const [moving, setMoving] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const groups = useMemo(() => groupBySource(course), [course]);
  const title = (t: string) => course.topics.find((x) => x.id === t)?.title ?? '';

  const day = days.find((d) => d.date === picked) ?? days[0];
  const update = (patch: Partial<PlanDay>) => onChange(days.map((d) => (d.date === day.date ? { ...d, ...patch } : d)));
  const done = days.filter((d) => d.done).length;
  const planned = new Set(days.flatMap((d) => d.topic_ids));
  const missing = course.topics.filter((t) => !planned.has(t.id)).length;

  function pick(date: string) {
    setAdding(false);
    if (moving && date !== day.date) {
      const topic = moving;
      onChange(
        days.map((d) => {
          if (d.date === day.date) return { ...d, topic_ids: d.topic_ids.filter((x) => x !== topic) };
          if (d.date === date) return { ...d, kind: d.kind === 'bos' ? 'calisma' : d.kind, missed: false, topic_ids: [...d.topic_ids.filter((x) => x !== topic), topic] };
          return d;
        }),
      );
    }
    setMoving(null);
    setPicked(date);
  }

  /** Seçili günü boş bırakır; o gün ve sonrası birer gün kayar. */
  function postpone() {
    const i = days.findIndex((d) => d.date === day.date);
    const later = days.slice(i).map((d) => ({ ...d, date: toISODate(addDays(parseISODate(d.date), 1)) }));
    onChange([...days.slice(0, i), { date: day.date, kind: 'bos', topic_ids: [], done: false }, ...later]);
  }

  const ids = day.topic_ids.join(',');
  const current = days.find((d) => d.id && d.id === plan.current_day_id);
  const ahead = !!current && current.date > today;
  const isReady = (d: PlanDay) => !!d.id && plan.ready_day_ids.includes(d.id);
  const openDay = (dayId: string) => router.push({ pathname: '/ders/[id]/bugun', params: { id: course.id, day: dayId } });
  return (
    <>
      <View accessibilityLiveRegion="polite" style={[styles.row, { backgroundColor: tints.yesil.bg, borderRadius: 12, paddingVertical: 8, paddingHorizontal: 12 }]}>
        <Icon name={status === 'kaydediliyor' ? 'refresh' : 'check'} size={16} color={tints.yesil.ink} width={3} />
        <T s={14} w="m" c={tints.yesil.ink} style={{ flex: 1 }}>
          {statusText[status]}
        </T>
      </View>
      {plan.notice && <PlanNotice notice={plan.notice} onClose={onDismissNotice} />}
      {current && (
        <Card tint="mor" style={[styles.row, { flexWrap: 'wrap' }]}>
          <View style={{ flex: 1, minWidth: 180 }}>
            <T w="b" c={tints.mor.ink}>
              {ahead ? 'Bugün için başka işin yok, istersen önden ilerle' : 'Sıradaki çalışman'}
            </T>
            <T s={13} c={colors.muted}>
              {days.indexOf(current) + 1}. gün · {kindLabel[current.kind]} · {current.topic_ids.length} konu · {isReady(current) ? 'hazır' : 'hazırlanıyor'}
            </T>
          </View>
          <Button title={ahead ? 'Sonraki güne geç' : 'Çalışmaya başla'} onPress={() => openDay(current.id!)} />
        </Card>
      )}
      <View style={styles.row}>
        <T s={14} c={colors.muted} style={{ flex: 1 }}>
          {days.length} günün {done} tanesi tamam{missing ? ` · ${missing} konu planda yok` : ''}
        </T>
        <Button title="Yeniden kur" icon="refresh" kind="plain" small onPress={onRestart} />
      </View>

      {moving && (
        <Card tint="yesil" style={[styles.row, { padding: 10 }]}>
          <T s={14} c={tints.yesil.ink} style={{ flex: 1 }}>
            “{title(moving)}” hangi güne gitsin? Takvimden seç.
          </T>
          <Button title="Vazgeç" kind="plain" tint="yesil" small onPress={() => setMoving(null)} />
        </Card>
      )}

      <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -3 }}>
        {days.map((d) => {
          const tint = kindTint[d.kind];
          const t = tint ? tints[tint] : { bg: colors.card, line: colors.border, ink: colors.muted };
          const on = d.date === day.date;
          return (
            <View key={d.date} style={{ width: `${100 / 7}%`, padding: 3 }}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${longDate(d.date)}: ${kindLabel[d.kind]}, ${d.topic_ids.length} konu${d.done ? ', tamam' : ''}`}
                accessibilityState={{ selected: on }}
                onPress={() => pick(d.date)}
                style={{ alignItems: 'center', paddingVertical: 7, borderRadius: 14, backgroundColor: t.bg, borderWidth: 2, borderColor: on ? t.ink : t.bg, minHeight: 66, opacity: d.done && !on ? 0.65 : 1 }}
              >
                <T s={11} c={t.ink}>
                  {d.date === today ? 'Bugün' : shortDay(d.date)}
                </T>
                <T s={17} w="b" c={t.ink} style={{ lineHeight: 22 }}>
                  {parseISODate(d.date).getDate()}
                </T>
                {d.done ? (
                  <Icon name="check" size={14} color={t.ink} width={3} />
                ) : (
                  <T s={11} c={t.ink} numberOfLines={1}>
                    {d.missed ? 'kaçtı' : d.topic_ids.length ? `${d.topic_ids.length} konu` : ' '}
                  </T>
                )}
              </Pressable>
            </View>
          );
        })}
      </View>
      <View style={[styles.wrap, { gap: 14 }]}>
        {(['calisma', 'test', 'tekrar'] as const).map((k) => (
          <View key={k} style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
            <View style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: tints[kindTint[k]!].fill }} />
            <T s={12} c={colors.muted}>
              {kindLabel[k]}
            </T>
          </View>
        ))}
      </View>

      <Card style={{ gap: 14 }}>
        <View style={styles.row}>
          <T s={17} w="b" style={{ flex: 1 }}>
            {longDate(day.date)}
          </T>
          <Chip label={day.done ? 'Tamam' : 'Tamamla'} active={day.done} tint="yesil" onPress={() => update({ done: !day.done })} />
        </View>
        <View style={styles.wrap}>
          {KINDS.map((k) => (
            <Chip key={k} label={kindLabel[k]} active={day.kind === k} tint={kindTint[k] ?? 'mor'} onPress={() => update({ kind: k, missed: false, topic_ids: k === 'bos' ? [] : day.topic_ids })} />
          ))}
        </View>
        {day.missed && (
          <T s={14} c={colors.muted}>
            Bu gün çalışılmadı. Konuları kalan günlere dağıtıldı.
          </T>
        )}
        {!day.done && day.topic_ids.length > 0 && (
          <T s={14} c={isReady(day) ? tints.yesil.ink : colors.muted}>
            {isReady(day) && day === current ? 'Notun ve testin hazır.' : isReady(day) ? 'Bu günün çalışması hazır, sırası gelince açılır.' : 'Çalışması sırası yaklaşınca kendiliğinden hazırlanır.'}
          </T>
        )}
        {day.topic_ids.map((t) => (
          <View key={t} style={styles.row}>
            <T style={{ flex: 1 }}>{title(t)}</T>
            <IconButton icon="move" label={`${title(t)}: başka güne taşı`} onPress={() => setMoving(t)} />
            <IconButton icon="close" label={`${title(t)}: bu günden çıkar`} onPress={() => update({ topic_ids: day.topic_ids.filter((x) => x !== t) })} />
          </View>
        ))}
        {day.topic_ids.length > 0 && (
          <View style={styles.wrap}>
            {day.id && (day.done || day.id === plan.current_day_id) && <Button title={day.done ? 'Notu ve sonucu aç' : 'Çalışmaya başla'} icon="book" small onPress={() => openDay(day.id!)} />}
            <Button title="Test çöz" icon="quiz" small tint="pembe" onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id: course.id, topics: ids } })} />
            <Button title="Kartlar" icon="cards" small tint="mavi" onPress={() => router.push({ pathname: '/ders/[id]/kartlar', params: { id: course.id, topics: ids } })} />
            <Button title="Açık uçlu" icon="pen" small tint="yesil" onPress={() => router.push({ pathname: '/ders/[id]/acik', params: { id: course.id, topics: ids } })} />
          </View>
        )}
        <View style={styles.wrap}>
          {day.kind !== 'bos' && <Button title={adding ? 'Seçimi bitir' : 'Konu ekle'} icon={adding ? 'check' : 'plus'} kind="soft" small onPress={() => setAdding(!adding)} />}
          {days.length < MAX_DAYS && <Button title="Bu günü boşalt, kalanı kaydır" kind="plain" small onPress={postpone} />}
        </View>
        {adding && <TopicPicker groups={groups} selected={day.topic_ids} onChange={(topic_ids) => update({ topic_ids })} />}
      </Card>
      {day.date > (plan.exam_date ?? '9999') && <ErrorNote text="Bu gün sınav tarihinden sonraya denk geliyor." />}
      <Card>
        <Choice label="Not uzunluğu" options={LENGTHS} value={plan.settings!.note_length} onChange={onLength} />
        <T s={13} c={colors.muted}>
          Hazır bekleyen ama okumadığın notlar da bu uzunlukta yenilenir.
        </T>
      </Card>
      <Reminder calendar={{ courseName: course.name, first: today, last: days[days.length - 1].date }} />
    </>
  );
}
