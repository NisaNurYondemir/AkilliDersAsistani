import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { View } from 'react-native';

import { groupBySource } from '../../../../components/topic-picker';
import { Accordion, Bar, Button, Card, ErrorNote, Focus, Loading, T, Tag, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { shortDay } from '../../../../lib/dates';
import { useBack } from '../../../../lib/nav';
import { colors, levelTint, tints } from '../../../../lib/theme';
import { type CourseDetail, type CourseProgress, type CourseStats, type DayActivity, type TopicProgress, type WeekSummary, levelLabel } from '../../../../lib/types';

export default function Ilerleme() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [data, setData] = useState<{ stats: CourseStats; progress: CourseProgress; course: CourseDetail } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      Promise.all([api.stats(id), api.progress(id), api.course(id)])
        .then(([stats, progress, course]) => setData({ stats, progress, course }))
        .catch((e) => setError(e.message));
    }, [id]),
  );

  return (
    <Focus title="İlerleme" onClose={back} maxWidth={760}>
      <ErrorNote text={error} />
      {!data ? (
        !error && <Loading />
      ) : (
        <>
          <View style={{ flexDirection: 'row', gap: 12 }}>
            <Card tint="yesil" style={{ flex: 1, gap: 0 }}>
              <T s={30} w="b" c={tints.yesil.ink}>
                {data.stats.streak} gün
              </T>
              <T s={13} c={colors.muted}>
                {data.stats.studied_today ? 'Bugün de çalıştın' : data.stats.streak ? 'Seri için bugün de çalış' : 'Seriye bugün başla'}
              </T>
            </Card>
            <Card tint="mor" style={{ flex: 1, gap: 0 }}>
              <T s={30} w="b" c={tints.mor.ink}>
                {data.stats.longest_streak} gün
              </T>
              <T s={13} c={colors.muted}>
                En uzun serin
              </T>
            </Card>
          </View>
          <Card>
            <T w="b">Son 7 gün</T>
            <WeekChart days={data.stats.days} />
            <Compare now={data.stats.this_week} before={data.stats.last_week} />
          </Card>
          {data.progress.weak.length > 0 && (
            <Card tint="pembe">
              <T w="b" c={tints.pembe.ink}>
                Önce bunlara çalış
              </T>
              <T>{data.progress.weak.map((t) => t.title).join(', ')}</T>
              <View style={styles.wrap}>
                <Button title="Test" icon="quiz" small tint="pembe" onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id, weak: '1' } })} />
                <Button
                  title="Kartlar"
                  icon="cards"
                  small
                  tint="pembe"
                  onPress={() => router.push({ pathname: '/ders/[id]/kartlar', params: { id, topics: data.progress.weak.map((t) => t.id).join(',') } })}
                />
              </View>
            </Card>
          )}
          {groupBySource(data.course).map((g) => {
            const rows = g.topics.map((t) => data.stats.topics.find((x) => x.id === t.id)).filter((t): t is TopicProgress => !!t);
            const solved = rows.filter((t) => t.level).length;
            return (
              <Accordion key={g.id} title={g.name} subtitle={`${rows.length} konunun ${solved} tanesinden soru çözdün`}>
                {[...rows]
                  .sort((a, b) => (a.accuracy ?? 101) - (b.accuracy ?? 101))
                  .map((t) => (
                    <TopicRow key={t.id} t={t} />
                  ))}
              </Accordion>
            );
          })}
          <T s={13} c={colors.muted}>
            Konu düzeyi son 10 cevabına göre hesaplanır: %60 altı zayıf, %60-80 orta, %80 üstü iyi.
          </T>
        </>
      )}
    </Focus>
  );
}

const SERIES = [
  { label: 'Doğru', color: tints.yesil.fill, of: (d: DayActivity) => d.correct },
  { label: 'Yanlış', color: tints.pembe.fill, of: (d: DayActivity) => d.questions - d.correct },
  { label: 'Açık uçlu', color: tints.mor.fill, of: (d: DayActivity) => d.open_answers },
  { label: 'Kart', color: tints.mavi.fill, of: (d: DayActivity) => d.cards },
];

function WeekChart({ days }: { days: DayActivity[] }) {
  const total = (d: DayActivity) => d.questions + d.open_answers + d.cards;
  const max = Math.max(1, ...days.map(total));
  const H = 96;
  return (
    <View style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
        {days.map((d) => (
          <View key={d.date} style={{ flex: 1, alignItems: 'center', gap: 4 }}>
            <T s={12} c={colors.muted}>
              {total(d) || ''}
            </T>
            <View style={{ width: '64%', maxWidth: 40, borderRadius: 8, overflow: 'hidden', gap: 2 }}>
              {[...SERIES].reverse().map((x) => {
                const n = x.of(d);
                return n > 0 && <View key={x.label} style={{ height: Math.max(3, (n / max) * H), backgroundColor: x.color }} />;
              })}
              {total(d) === 0 && <View style={{ height: 3, backgroundColor: colors.border }} />}
            </View>
            <T s={12} c={colors.muted}>
              {shortDay(d.date)}
            </T>
          </View>
        ))}
      </View>
      <View style={[styles.wrap, { gap: 14 }]}>
        {SERIES.map((x) => (
          <View key={x.label} style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
            <View style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: x.color }} />
            <T s={12} c={colors.muted}>
              {x.label}
            </T>
          </View>
        ))}
      </View>
    </View>
  );
}

function Compare({ now, before }: { now: WeekSummary; before: WeekSummary }) {
  const delta = now.accuracy !== null && before.accuracy !== null ? now.accuracy - before.accuracy : null;
  return (
    <T s={14} c={colors.muted}>
      Bu hafta {now.active_days} gün: {now.questions} soru, {now.open_answers} açık uçlu, {now.cards} kart.
      {now.accuracy !== null && ` Test başarın %${now.accuracy}`}
      {delta !== null && `, geçen haftadan ${delta === 0 ? 'farksız' : `${Math.abs(delta)} puan ${delta > 0 ? 'yüksek' : 'düşük'}`}`}
      {now.accuracy !== null && '.'}
      {now.questions === 0 && before.questions > 0 && ` Geçen hafta ${before.questions} soru çözmüştün.`}
    </T>
  );
}

function TopicRow({ t }: { t: TopicProgress }) {
  return (
    <View style={{ gap: 5 }}>
      <View style={styles.row}>
        <T s={14} style={{ flex: 1 }}>
          {t.title}
        </T>
        <Tag tint={t.level ? levelTint[t.level] : 'mavi'} label={t.level ? `${levelLabel[t.level]} · ${t.correct}/${t.answered}` : 'Yeni'} />
      </View>
      {t.level && <Bar pct={t.accuracy ?? 0} tint={levelTint[t.level]} />}
      {t.cards > 0 && (
        <T s={12} c={colors.muted}>
          {t.learned}/{t.cards} kart öğrenildi{t.due ? `, ${t.due} tekrar bekliyor` : ''}
        </T>
      )}
    </View>
  );
}
