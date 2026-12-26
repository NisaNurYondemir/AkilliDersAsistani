import { useRouter } from 'expo-router';
import { useEffect } from 'react';
import { ActivityIndicator, Pressable, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { jobTarget, jobTitle, useJobs } from '../lib/jobs';
import { colors, tints } from '../lib/theme';
import type { Job } from '../lib/types';
import { Icon } from './icon';
import { Button, Card, IconButton, Loading, T, styles } from './ui';

/** Hazırlanırken gösterilen bekleme kartı: ekranda beklemek gerekmez. */
export function Preparing({ text, onLeave }: { text: string; onLeave: () => void }) {
  return (
    <Card style={{ alignItems: 'center', padding: 24 }}>
      <Loading text={text} />
      <T s={14} c={colors.muted} style={{ textAlign: 'center' }}>
        Burada beklemene gerek yok. Hazır olunca haber veririm.
      </T>
      <Button title="Bu arada başka şey çalış" kind="soft" onPress={onLeave} />
    </Card>
  );
}

/** Ders sayfasındaki liste: hazırlananlar, hazır olanlar ve hata verenler. */
export function JobPanel({ courseId }: { courseId: string }) {
  const { jobs } = useJobs();
  const mine = jobs.filter((j) => j.course_id === courseId && !j.auto);
  if (!mine.length) return null;
  return (
    <Card style={{ gap: 4, paddingVertical: 10 }}>
      {mine.map((j) => (
        <JobRow key={j.id} job={j} />
      ))}
    </Card>
  );
}

function JobRow({ job }: { job: Job }) {
  const router = useRouter();
  const { retry, dismiss } = useJobs();
  const status = { suruyor: 'hazırlanıyor', hazir: 'hazır', hata: 'hazırlanamadı' }[job.status];
  return (
    <View style={[styles.row, { minHeight: 40 }]}>
      <View style={{ width: 20, alignItems: 'center' }}>
        {job.status === 'suruyor' ? (
          <ActivityIndicator size="small" color={tints.mor.ink} />
        ) : job.status === 'hazir' ? (
          <Icon name="check" color={tints.yesil.ink} width={3} />
        ) : (
          <Icon name="close" color={tints.kirmizi.ink} width={3} />
        )}
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <T s={14}>
          {jobTitle[job.kind]} {status}
        </T>
        {job.error && (
          <T s={13} c={tints.kirmizi.ink}>
            {job.error}
          </T>
        )}
      </View>
      {job.status === 'hazir' && (
        <Button
          title="Aç"
          small
          tint="yesil"
          onPress={() => {
            dismiss(job.id);
            router.push(jobTarget(job));
          }}
        />
      )}
      {job.status === 'hata' && <Button title="Tekrar dene" small kind="soft" tint="kirmizi" onPress={() => retry(job.id).catch(() => {})} />}
      {job.status !== 'suruyor' && <IconButton icon="close" label="Listeden kaldır" onPress={() => dismiss(job.id)} />}
    </View>
  );
}

const TOAST_MS = 9000;

/** Öğrenci başka ekrandayken biten işi üstte kısaca haber verir. */
export function JobToast() {
  const router = useRouter();
  const inset = useSafeAreaInsets();
  const { fresh, clearFresh, dismiss } = useJobs();
  useEffect(() => {
    if (!fresh) return;
    const timer = setTimeout(clearFresh, TOAST_MS);
    return () => clearTimeout(timer);
    // Yalnız yeni iş gelince süre yeniden başlar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fresh]);
  if (!fresh) return null;
  const ok = fresh.status === 'hazir';
  const t = ok ? tints.yesil : tints.kirmizi;
  return (
    <View style={{ position: 'absolute', top: inset.top + 10, left: 12, right: 12, alignItems: 'center', pointerEvents: 'box-none' }}>
      <View
        accessibilityRole="alert"
        style={[styles.row, { backgroundColor: t.bg, borderColor: t.fill, borderWidth: 1, borderRadius: 16, padding: 8, paddingLeft: 14, maxWidth: 460, boxShadow: '0 6px 20px rgba(59, 64, 88, 0.14)' }]}
      >
        <Pressable
          accessibilityRole="link"
          style={{ flexShrink: 1 }}
          onPress={() => {
            if (ok) {
              dismiss(fresh.id);
              router.push(jobTarget(fresh));
            } else {
              clearFresh();
              router.push({ pathname: '/ders/[id]', params: { id: fresh.course_id } });
            }
          }}
        >
          <T s={14} w="m" c={t.ink}>
            {jobTitle[fresh.kind]} {ok ? 'hazır, aç' : 'hazırlanamadı, bak'}
          </T>
          <T s={12} c={colors.muted} numberOfLines={1}>
            {fresh.course_name}
          </T>
        </Pressable>
        <IconButton icon="close" label="Kapat" onPress={clearFresh} />
      </View>
    </View>
  );
}
