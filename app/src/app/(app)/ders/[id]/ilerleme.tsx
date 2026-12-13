import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { shortDay } from '../../../../lib/dates';
import { colors } from '../../../../lib/theme';
import {
  type CourseProgress,
  type CourseStats,
  type DayActivity,
  type TopicProgress,
  type WeekSummary,
  levelColor,
  levelLabel,
} from '../../../../lib/types';

const GREEN = '#1E7D3A';
const CARD_COLOR = '#8AA4F5';

export default function Ilerleme() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [stats, setStats] = useState<CourseStats | null>(null);
  const [progress, setProgress] = useState<CourseProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      Promise.all([api.stats(id), api.progress(id)])
        .then(([s, p]) => {
          setStats(s);
          setProgress(p);
        })
        .catch((e) => setError(e.message));
    }, [id]),
  );

  const topics = stats?.topics ?? [];
  const tested = topics.filter((t) => t.level);
  const untested = topics.filter((t) => !t.level);
  const sorted = [...tested].sort((a, b) => (a.accuracy ?? 0) - (b.accuracy ?? 0));

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Ders</Text>
      </Pressable>
      <Text style={styles.h1}>İlerleme</Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {!stats && !error && <ActivityIndicator color={colors.primary} />}

      {stats && (
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
          <View style={{ flexDirection: 'row', gap: 12 }}>
            <Card style={{ flex: 1 }}>
              <Text style={{ fontSize: 34, fontWeight: '700', color: colors.primary }}>{stats.streak}</Text>
              <Text style={styles.body}>günlük seri</Text>
              <Text style={styles.muted}>
                {stats.studied_today ? 'Bugün çalıştın.' : stats.streak ? 'Seriyi korumak için bugün de çalış.' : 'Bugün başla!'}
              </Text>
            </Card>
            <Card style={{ flex: 1 }}>
              <Text style={{ fontSize: 34, fontWeight: '700', color: colors.text }}>{stats.longest_streak}</Text>
              <Text style={styles.body}>en uzun seri</Text>
              <Text style={styles.muted}>Test, açık uçlu soru ya da kart tekrarı yapılan günler sayılır.</Text>
            </Card>
          </View>

          <Card>
            <Text style={styles.h2}>Son 7 gün</Text>
            <WeekChart days={stats.days} />
            <Compare now={stats.this_week} before={stats.last_week} />
          </Card>

          {!!progress?.weak.length && (
            <Card>
              <Text style={styles.h2}>Önce bunlara çalış</Text>
              <Text style={styles.body}>{progress.weak.map((t) => t.title).join(', ')}</Text>
              <Button title="Zayıf konulardan test" onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id, weak: '1' } })} />
              <Button
                title="Zayıf konuların kartlarını çalış"
                kind="secondary"
                onPress={() =>
                  router.push({ pathname: '/ders/[id]/kartlar', params: { id, topics: progress.weak.map((t) => t.id).join(',') } })
                }
              />
            </Card>
          )}

          <Card>
            <Text style={styles.h2}>Konu başarısı</Text>
            <Text style={styles.muted}>Her konunun son 10 cevabına göre: %60 altı zayıf, %60-80 orta, %80 üstü iyi.</Text>
            {tested.length === 0 && (
              <Text style={styles.body}>Henüz soru çözülmedi. Birkaç test çözünce konuların burada görünür.</Text>
            )}
            {sorted.map((t) => (
              <TopicRow key={t.id} t={t} />
            ))}
          </Card>

          {untested.length > 0 && (
            <Card>
              <Text style={styles.h2}>Henüz soru çözülmemiş konular</Text>
              {untested.map((t) => (
                <TopicRow key={t.id} t={t} />
              ))}
            </Card>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}

function WeekChart({ days }: { days: DayActivity[] }) {
  const max = Math.max(1, ...days.map((d) => d.questions + d.open_answers + d.cards));
  const H = 120;
  return (
    <View style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: 8, height: H + 20 }}>
        {days.map((d) => {
          const total = d.questions + d.open_answers + d.cards;
          const seg = (n: number) => (n / max) * H;
          return (
            <View key={d.date} style={{ flex: 1, alignItems: 'center', gap: 4 }}>
              <Text style={{ fontSize: 11, color: colors.muted }}>{total || ''}</Text>
              <View style={{ width: '70%', borderRadius: 4, overflow: 'hidden' }}>
                <View style={{ height: seg(d.cards), backgroundColor: CARD_COLOR }} />
                <View style={{ height: seg(d.open_answers), backgroundColor: '#B7791F' }} />
                <View style={{ height: seg(d.questions - d.correct), backgroundColor: colors.danger }} />
                <View style={{ height: seg(d.correct), backgroundColor: GREEN }} />
                {total === 0 && <View style={{ height: 2, backgroundColor: colors.border }} />}
              </View>
            </View>
          );
        })}
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        {days.map((d) => (
          <Text key={d.date} style={{ flex: 1, textAlign: 'center', fontSize: 12, color: colors.muted }}>
            {shortDay(d.date)}
          </Text>
        ))}
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        <Legend color={GREEN} label="Doğru" />
        <Legend color={colors.danger} label="Yanlış" />
        <Legend color="#B7791F" label="Açık uçlu" />
        <Legend color={CARD_COLOR} label="Kart tekrarı" />
      </View>
    </View>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
      <View style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: color }} />
      <Text style={{ fontSize: 12, color: colors.muted }}>{label}</Text>
    </View>
  );
}

function Compare({ now, before }: { now: WeekSummary; before: WeekSummary }) {
  const delta = now.accuracy !== null && before.accuracy !== null ? now.accuracy - before.accuracy : null;
  return (
    <View style={{ gap: 4, paddingTop: 8, borderTopWidth: 1, borderTopColor: colors.border }}>
      <Text style={styles.body}>
        Bu hafta {now.active_days} gün çalıştın: {now.questions} test sorusu, {now.open_answers} açık uçlu soru, {now.cards} kart tekrarı.
      </Text>
      {now.accuracy !== null && (
        <Text style={styles.body}>
          Test başarın %{now.accuracy}
          {delta !== null && (
            <Text style={{ color: delta >= 0 ? GREEN : colors.danger, fontWeight: '600' }}>
              {' '}
              ({delta >= 0 ? '+' : ''}
              {delta} puan, geçen hafta %{before.accuracy})
            </Text>
          )}
        </Text>
      )}
      {now.questions === 0 && before.questions > 0 && (
        <Text style={styles.muted}>Geçen hafta {before.questions} soru çözmüştün.</Text>
      )}
    </View>
  );
}

function TopicRow({ t }: { t: TopicProgress }) {
  const color = t.level ? levelColor[t.level] : colors.muted;
  return (
    <View style={{ gap: 4, paddingVertical: 6 }}>
      <View style={styles.row}>
        <Text style={[styles.body, { flex: 1 }]}>{t.title}</Text>
        {t.level && (
          <Text style={{ color, fontWeight: '600', fontSize: 13 }}>
            {levelLabel[t.level]} · {t.correct}/{t.answered}
          </Text>
        )}
      </View>
      {t.level && (
        <View style={{ height: 8, borderRadius: 4, backgroundColor: colors.border, overflow: 'hidden' }}>
          <View style={{ width: `${t.accuracy ?? 0}%`, height: 8, backgroundColor: color }} />
        </View>
      )}
      {t.cards > 0 && (
        <Text style={styles.muted}>
          Kartlar: {t.learned}/{t.cards} öğrenildi{t.due ? ` · ${t.due} tekrar bekliyor` : ''}
        </Text>
      )}
    </View>
  );
}
