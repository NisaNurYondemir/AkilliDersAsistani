import * as DocumentPicker from 'expo-document-picker';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, TextInput, View, useWindowDimensions } from 'react-native';

import { Icon, type IconName } from '../../../../components/icon';
import {
  Accordion,
  Bar,
  Button,
  Card,
  ConfirmLink,
  ErrorNote,
  IconButton,
  Loading,
  Page,
  Ring,
  T,
  Tag,
  styles,
} from '../../../../components/ui';
import { JobPanel } from '../../../../components/jobs';
import { PlanNotice } from '../../../../components/plan-notice';
import { ACCEPTED_TYPES, api } from '../../../../lib/api';
import { parseISODate } from '../../../../lib/dates';
import { useJobs } from '../../../../lib/jobs';
import { message } from '../../../../lib/nav';
import { refreshCards } from '../../../../lib/offline';
import { type Tint, colors, tints } from '../../../../lib/theme';
import { type CourseDetail, type CourseProgress, type CourseStats, type DocumentRow, type StudyPlan, kindLabel, statusLabel } from '../../../../lib/types';

export default function DersPaneli() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { width } = useWindowDimensions();
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [progress, setProgress] = useState<CourseProgress | null>(null);
  const [stats, setStats] = useState<CourseStats | null>(null);
  const [plan, setPlan] = useState<StudyPlan | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [c, p, s, pl] = await Promise.all([api.course(id), api.progress(id), api.stats(id), api.plan(id)]);
      setCourse(c);
      setProgress(p);
      setStats(s);
      setPlan(pl);
      refreshCards(id).catch(() => {}); // kartları internetsiz çalışmak için cihaza kaydet
    } catch (e) {
      setError(message(e, 'Ders yüklenemedi.'));
    }
  }, [id]);

  // Test ya da kart ekranından dönünce başarı ve kart sayıları tazelensin.
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  const processing = !!course?.documents.some((d) => d.status !== 'hazir' && d.status !== 'hata');
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [processing, load]);

  async function upload() {
    setError(null);
    const result = await DocumentPicker.getDocumentAsync({ type: ACCEPTED_TYPES, multiple: true });
    if (result.canceled) return;
    setUploading(true);
    try {
      for (const asset of result.assets) {
        await api.upload(id, asset);
        await load();
      }
    } catch (e) {
      setError(message(e, 'Yükleme başarısız.'));
    } finally {
      setUploading(false);
    }
  }

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(message(e, 'İşlem yapılamadı.'));
    }
    await load();
  }

  if (!course) return <Page>{error ? <ErrorNote text={error} /> : <Loading />}</Page>;

  const wide = width >= 1000;
  const ready = course.documents.some((d) => d.status === 'hazir');
  const sources = <Sources course={course} uploading={uploading} onUpload={upload} act={act} />;
  const success = progress && stats && <Success id={id} progress={progress} stats={stats} />;
  const center = (
    <>
      <Ask course={course} ready={ready} />
      <JobPanel courseId={id} />
      {plan?.notice && (
        <PlanNotice
          notice={plan.notice}
          onClose={() => {
            setPlan({ ...plan, notice: null });
            api.dismissPlanNotice(id).catch(() => {});
          }}
        />
      )}
      {plan && ready && <Today id={id} plan={plan} course={course} />}
      <Activities course={course} ready={ready} progress={progress} />
    </>
  );

  return (
    <Page
      maxWidth={1320}
      header={
        <View style={styles.row}>
          <IconButton icon="back" label="Derslerim" onPress={() => router.replace('/derslerim')} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <T s={22} w="b" numberOfLines={1}>
              {course.name}
            </T>
          </View>
          <Pressable accessibilityRole="link" onPress={() => router.push({ pathname: '/ders/[id]/takvim', params: { id } })}>
            <Tag tint="yesil" label={examLine(course.exam_date)} />
          </Pressable>
        </View>
      }
    >
      <ErrorNote text={error} />
      {wide ? (
        <View style={{ flexDirection: 'row', gap: 18, alignItems: 'flex-start' }}>
          <View style={{ width: 290, gap: 14 }}>{sources}</View>
          <View style={{ flex: 1, gap: 14, minWidth: 0 }}>{center}</View>
          <View style={{ width: 270, gap: 14 }}>{success}</View>
        </View>
      ) : (
        <View style={{ gap: 14 }}>
          {!ready && sources}
          {center}
          {ready && (
            <Accordion title="Kaynaklar" subtitle={`${course.documents.length} dosya · ${course.topics.length} konu`} initial={processing}>
              {sources}
            </Accordion>
          )}
          {success && ready && (
            <Accordion title="Başarı durumun" subtitle={successLine(progress!)}>
              {success}
            </Accordion>
          )}
        </View>
      )}
      <View style={{ alignItems: 'center', marginTop: 12 }}>
        <ConfirmLink
          label="Dersi sil"
          question="Ders; dosyaları, testleri ve kartlarıyla silinsin mi?"
          onConfirm={async () => {
            try {
              await api.deleteCourse(id);
              router.replace('/derslerim');
            } catch (e) {
              setError(message(e, 'Silinemedi.'));
            }
          }}
        />
      </View>
    </Page>
  );
}

// --- Sol: kaynaklar ---------------------------------------------------------

function Sources({ course, uploading, onUpload, act }: { course: CourseDetail; uploading: boolean; onUpload: () => void; act: (fn: () => Promise<unknown>) => Promise<void> }) {
  return (
    <View style={{ gap: 10 }}>
      <Pressable
        accessibilityRole="button"
        onPress={onUpload}
        disabled={uploading}
        style={({ pressed }) => [
          styles.card,
          { borderStyle: 'dashed', borderColor: tints.mavi.fill, backgroundColor: tints.mavi.bg, alignItems: 'center', gap: 4, opacity: pressed || uploading ? 0.7 : 1 },
        ]}
      >
        <Icon name="upload" size={24} color={tints.mavi.ink} />
        <T w="m" c={tints.mavi.ink}>
          {uploading ? 'Yükleniyor…' : 'Kaynak yükle'}
        </T>
        <T s={13} c={colors.muted} style={{ textAlign: 'center' }}>
          PDF ya da PPTX, taranmış olabilir
        </T>
      </Pressable>
      {course.documents.map((d) => (
        <Source key={d.id} doc={d} course={course} act={act} />
      ))}
    </View>
  );
}

function Source({ doc, course, act }: { doc: DocumentRow; course: CourseDetail; act: (fn: () => Promise<unknown>) => Promise<void> }) {
  const router = useRouter();
  const topics = course.topics.filter((t) => t.document_id === doc.id);
  const remove = <ConfirmLink label="Dosyayı sil" question="Konuları ve kartlarıyla silinsin mi?" onConfirm={() => act(() => api.deleteDocument(doc.id))} />;
  if (doc.status !== 'hazir') {
    const failed = doc.status === 'hata';
    return (
      <Card tint={failed ? 'kirmizi' : undefined} style={{ gap: 6 }}>
        <View style={styles.row}>
          <T w="m" numberOfLines={2} style={{ flex: 1 }}>
            {doc.file_name}
          </T>
          {failed ? <Icon name="close" size={16} color={tints.kirmizi.ink} width={3} /> : <ActivityIndicator size="small" color={tints.mor.ink} />}
        </View>
        <T s={13} c={failed ? tints.kirmizi.ink : colors.muted}>
          {failed ? doc.error : (doc.note ?? `${statusLabel[doc.status]}…`)}
        </T>
        {failed && (
          <View style={[styles.row, { flexWrap: 'wrap' }]}>
            <Button title="Yeniden dene" icon="refresh" small kind="primary" tint="kirmizi" onPress={() => act(() => api.retryDocument(doc.id))} />
            {remove}
          </View>
        )}
      </Card>
    );
  }
  return (
    <Accordion
      tint="yesil"
      title={doc.file_name}
      subtitle={`Hazır · ${doc.page_count ?? '?'} sayfa · ${topics.length} konu`}
      left={
        <View style={{ paddingLeft: 4 }}>
          <Icon name="check" size={16} color={tints.yesil.ink} width={3} />
        </View>
      }
    >
      <View style={{ gap: 4 }}>
        {topics.map((t) => (
          <T key={t.id} s={14}>
            • {t.title}
          </T>
        ))}
      </View>
      <View style={styles.wrap}>
        <Button title="Özeti" icon="book" small kind="soft" onPress={() => router.push({ pathname: '/ders/[id]/ozetler', params: { id: course.id, docs: doc.id } })} />
        <Button
          title="Kartları"
          icon="cards"
          small
          kind="soft"
          tint="mavi"
          disabled={!topics.length}
          onPress={() => router.push({ pathname: '/ders/[id]/kartlar', params: { id: course.id, topics: topics.map((t) => t.id).join(',') } })}
        />
        <Button
          title="Bundan test"
          icon="quiz"
          small
          kind="soft"
          tint="pembe"
          disabled={!topics.length}
          onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id: course.id, topics: topics.map((t) => t.id).join(',') } })}
        />
        <Button title="Sayfalar" icon="file" small kind="soft" tint="mavi" onPress={() => router.push({ pathname: '/kaynak/[docId]', params: { docId: doc.id, page: '1' } })} />
      </View>
      {remove}
    </Accordion>
  );
}

// --- Orta: soru kutusu ve çalışma seçenekleri ----------------------------------

function Ask({ course, ready }: { course: CourseDetail; ready: boolean }) {
  const router = useRouter();
  const [q, setQ] = useState('');
  const send = (text: string) => {
    if (text.trim().length < 2) return;
    setQ('');
    router.push({ pathname: '/ders/[id]/sor', params: { id: course.id, q: text.trim() } });
  };
  const samples = course.topics.slice(0, 3).map((t) => `${t.title}: basit bir örnekle anlat`);
  return (
    <Card tint="mor" style={{ padding: 20, gap: 12 }}>
      <T s={22} w="b" c={tints.mor.ink}>
        Aklına takılanı sor
      </T>
      <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: colors.card, borderRadius: 16, borderWidth: 1, borderColor: tints.mor.line, padding: 6, gap: 6 }}>
        <TextInput
          accessibilityLabel="Sorun"
          style={[styles.input, { flex: 1, minWidth: 0, borderWidth: 0, backgroundColor: 'transparent', fontSize: 17 }]}
          placeholder={ready ? 'Ne öğrenmek istersin?' : 'Kaynaksız da sorabilirsin'}
          placeholderTextColor={colors.muted}
          value={q}
          onChangeText={setQ}
          onSubmitEditing={() => send(q)}
          returnKeyType="send"
        />
        <Button title="Sor" icon="send" onPress={() => send(q)} disabled={q.trim().length < 2} />
      </View>
      {samples.length > 0 && (
        <View style={styles.wrap}>
          {samples.map((x) => (
            <Pressable
              key={x}
              accessibilityRole="button"
              onPress={() => send(x)}
              style={{ backgroundColor: colors.card, borderRadius: 999, paddingVertical: 5, paddingHorizontal: 12, maxWidth: '100%' }}
            >
              <T s={13} c={tints.mor.ink} numberOfLines={1}>
                {x}
              </T>
            </Pressable>
          ))}
        </View>
      )}
    </Card>
  );
}

function Today({ id, plan, course }: { id: string; plan: StudyPlan; course: CourseDetail }) {
  const router = useRouter();
  const day = plan.days.find((d) => d.id && d.id === plan.current_day_id);
  if (!day) return null;
  const ahead = day.date > plan.today;
  const names = day.topic_ids.map((t) => course.topics.find((x) => x.id === t)?.title).filter(Boolean);
  return (
    <Card tint="yesil" style={[styles.row, { flexWrap: 'wrap' }]}>
      <Icon name={ahead ? 'check' : 'calendar'} color={tints.yesil.ink} />
      <View style={{ flex: 1, minWidth: 170 }}>
        <T w="b" c={tints.yesil.ink}>
          {ahead ? 'Bugün için başka çalışman yok' : `Bugünkü çalışman: ${plan.days.indexOf(day) + 1}. gün, ${kindLabel[day.kind].toLocaleLowerCase('tr')}`}
        </T>
        <T s={13} c={colors.muted} numberOfLines={1}>
          {ahead ? 'İstersen sonraki güne önden geç: ' : ''}
          {names.join(', ')}
        </T>
      </View>
      <Button title={ahead ? 'Önden ilerle' : 'Çalış'} tint="yesil" kind={ahead ? 'soft' : 'primary'} onPress={() => router.push({ pathname: '/ders/[id]/bugun', params: { id, day: day.id! } })} />
    </Card>
  );
}

function Activities({ course, ready, progress }: { course: CourseDetail; ready: boolean; progress: CourseProgress | null }) {
  const router = useRouter();
  const params = { id: course.id };
  const { usage } = useJobs();
  const cards = progress?.cards;
  const items: { icon: IconName; tint: Tint; title: string; sub: string; go: () => void; off?: boolean }[] = [
    { icon: 'quiz', tint: 'pembe', title: 'Test çöz', sub: 'Kolay, orta, zor ya da karışık', go: () => router.push({ pathname: '/ders/[id]/test', params }) },
    {
      icon: 'cards',
      tint: 'mavi',
      title: 'Flashcard',
      sub: cards?.running ? 'Hazırlanıyor…' : cards?.due ? `${cards.due} kart bekliyor` : cards?.total ? 'Bugünlük tamam' : 'Kartlarını oluştur',
      go: () => router.push({ pathname: '/ders/[id]/kartlar', params }),
    },
    { icon: 'pen', tint: 'yesil', title: 'Açık uçlu soru', sub: 'Yaz, puanını ve eksiğini gör', go: () => router.push({ pathname: '/ders/[id]/acik', params }) },
    { icon: 'book', tint: 'mor', title: 'Konu özetleri', sub: 'Bir ya da birkaç kaynaktan', go: () => router.push({ pathname: '/ders/[id]/ozetler', params }) },
    { icon: 'calendar', tint: 'yesil', title: 'Çalışma planı', sub: 'Günlük not, test ve tekrar', go: () => router.push({ pathname: '/ders/[id]/takvim', params }) },
    { icon: 'map', tint: 'mavi', title: 'Kavram haritası', sub: 'Konular nasıl bağlanıyor', go: () => router.push({ pathname: '/ders/[id]/harita', params }), off: course.topics.length < 2 },
  ];
  return (
    <View style={{ gap: 10 }}>
      <View style={[styles.wrap, { gap: 12 }]}>
        {items.map((x) => {
          const t = tints[x.tint];
          const off = !ready || x.off;
          return (
            <Pressable
              key={x.title}
              accessibilityRole="link"
              accessibilityState={{ disabled: off }}
              disabled={off}
              onPress={x.go}
              style={({ pressed }) => [
                styles.card,
                { flexGrow: 1, flexBasis: '30%', minWidth: 145, backgroundColor: t.bg, borderColor: t.line, gap: 6, opacity: off ? 0.5 : pressed ? 0.75 : 1 },
              ]}
            >
              <Icon name={x.icon} size={24} color={t.ink} />
              <T w="b" c={t.ink} style={{ marginTop: 6 }}>
                {x.title}
              </T>
              <T s={13} c={colors.muted}>
                {x.sub}
              </T>
            </Pressable>
          );
        })}
      </View>
      {ready && !!usage?.limit && (
        <T s={13} c={colors.muted} style={{ textAlign: 'center' }}>
          Bugün {Math.max(0, usage.limit - usage.used)} hazırlama hakkın kaldı. Sohbet ve hazır içerikler bundan düşmez.
        </T>
      )}
      {!ready && (
        <T s={14} c={colors.muted} style={{ textAlign: 'center' }}>
          Çalışma seçenekleri ilk kaynağın hazır olunca açılır.
        </T>
      )}
    </View>
  );
}

// --- Sağ: genel başarı --------------------------------------------------------

function overall(p: CourseProgress): number | null {
  const answered = p.topics.reduce((n, t) => n + t.answered, 0);
  const correct = p.topics.reduce((n, t) => n + t.correct, 0);
  return answered ? Math.round((100 * correct) / answered) : null;
}

function successLine(p: CourseProgress) {
  const pct = overall(p);
  return pct === null ? 'İlk testini çözünce görünür' : `%${pct} doğru${p.weak.length ? ` · ${p.weak.length} zayıf konu` : ''}`;
}

function Success({ id, progress, stats }: { id: string; progress: CourseProgress; stats: CourseStats }) {
  const router = useRouter();
  const pct = overall(progress);
  const count = (l: string | null) => progress.topics.filter((t) => t.level === l).length;
  return (
    <View style={{ gap: 14 }}>
      <Card style={{ alignItems: 'center', gap: 12 }}>
        <Ring pct={pct} label="genel başarı" />
        <T s={14} c={colors.muted} style={{ textAlign: 'center' }}>
          {pct === null ? 'İlk testini çözünce başarın burada görünür.' : pct >= 80 ? 'Çok iyi gidiyorsun.' : pct >= 60 ? 'Sağlam ilerliyorsun.' : 'Zayıf konularından başla.'}
        </T>
        <View style={[styles.wrap, { justifyContent: 'center', gap: 6 }]}>
          <Tag tint="yesil" label={`${count('iyi')} iyi`} />
          <Tag tint="mor" label={`${count('orta')} orta`} />
          <Tag tint="pembe" label={`${count('zayif')} zayıf`} />
          <Tag tint="mavi" label={`${count(null)} yeni`} />
        </View>
      </Card>
      <Card tint="yesil" style={[styles.row, { padding: 12 }]}>
        <Icon name="flame" size={24} color={tints.yesil.ink} />
        <View style={{ flex: 1 }}>
          <T w="b" c={tints.yesil.ink}>
            {stats.streak ? `${stats.streak} gün üst üste` : 'Seriye bugün başla'}
          </T>
          <T s={13} c={colors.muted}>
            Bu hafta {stats.this_week.questions} soru, {stats.this_week.cards} kart
          </T>
        </View>
      </Card>
      {progress.weak.length > 0 && (
        <Card style={{ gap: 12 }}>
          <T w="m">Önce bunlar</T>
          {progress.weak.slice(0, 3).map((t) => (
            <View key={t.id} style={{ gap: 4 }}>
              <T s={14} numberOfLines={1}>
                {t.title}
              </T>
              <Bar pct={t.accuracy ?? 0} tint="pembe" />
            </View>
          ))}
          <Button title="Zayıf konulardan test" kind="soft" tint="pembe" small onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id, weak: '1' } })} />
        </Card>
      )}
      <Button title="Ayrıntılı ilerleme" icon="chart" kind="plain" small onPress={() => router.push({ pathname: '/ders/[id]/ilerleme', params: { id } })} />
    </View>
  );
}

function examLine(exam?: string | null) {
  if (!exam) return 'Sınav tarihi ekle';
  const today = new Date();
  today.setHours(12, 0, 0, 0);
  const days = Math.round((parseISODate(exam).getTime() - today.getTime()) / 86_400_000);
  if (days < 0) return 'Sınav geçti';
  return days === 0 ? 'Sınav bugün!' : `Sınava ${days} gün`;
}
