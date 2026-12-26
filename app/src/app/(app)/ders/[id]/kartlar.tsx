import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Preparing } from '../../../../components/jobs';
import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Button, Card, ErrorNote, Focus, Loading, T, Tag, styles } from '../../../../components/ui';
import { NetworkError, api } from '../../../../lib/api';
import { applyLocal, cachedCards, dueNow, pendingReviews, refreshCards, reviewOffline } from '../../../../lib/offline';
import { useJob } from '../../../../lib/jobs';
import { scheduleNextReminder } from '../../../../lib/reminders';
import { useBack } from '../../../../lib/nav';
import { colors, tints } from '../../../../lib/theme';
import type { CourseDetail, CourseProgress, OfflineCard } from '../../../../lib/types';

export default function Kartlar() {
  const { id, topics } = useLocalSearchParams<{ id: string; topics?: string }>();
  const router = useRouter();
  const back = useBack(id);
  // Çalışılacak konular; null ise önce kaynak seçilir.
  const [chosen, setChosen] = useState<string[] | null>(topics ? topics.split(',') : null);
  const [selected, setSelected] = useState<string[] | null>(null);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [progress, setProgress] = useState<CourseProgress | null>(null);
  const [queue, setQueue] = useState<OfflineCard[] | null>(null);
  const [offline, setOffline] = useState<{ savedAt: string | null; pending: number } | null>(null);
  const [showBack, setShowBack] = useState(false);
  const [done, setDone] = useState({ known: 0, again: 0, learned: 0 });
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const cards = await refreshCards(id); // bekleyen çevrimdışı tekrarları da gönderir
      const [p, c] = await Promise.all([api.progress(id), api.course(id)]);
      setProgress(p);
      setCourse(c);
      setQueue(dueNow(cards, chosen ?? undefined));
      setOffline(null);
      setShowBack(false);
    } catch (e) {
      if (!(e instanceof NetworkError)) {
        setError(e instanceof Error ? e.message : 'Kartlar yüklenemedi.');
        return;
      }
      // İnternet yok: cihazda saklanan kartlarla devam et.
      const { cards, savedAt } = await cachedCards(id);
      const due = dueNow(cards, chosen ?? undefined);
      setOffline({ savedAt, pending: (await pendingReviews()).length });
      setProgress({ topics: [], weak: [], cards: { total: cards.length, learned: 0, due: due.length, running: false, error: null } });
      setQueue(due);
      setShowBack(false);
    }
  }, [id, chosen]);

  useEffect(() => {
    load();
  }, [load]);

  const pick = selected ?? course?.topics.map((t) => t.id) ?? [];
  const stat = (progress?.topics ?? []).filter((t) => pick.includes(t.id));
  const due = stat.reduce((n, t) => n + t.due, 0);
  const missing = stat.filter((t) => t.cards === 0).length;
  // Kart hazırlanınca aynı seçimle çalışmaya geçilir.
  const job = useJob(id, 'kart', (done) => {
    if (done.result?.added === 0) setNote('Seçtiğin konuların kartları zaten hazır.');
    setChosen(done.params.topic_ids ?? pick);
  });

  async function answer(known: boolean) {
    if (!queue?.length) return;
    const [card, ...rest] = queue;
    setShowBack(false);
    setNote(null);
    // "Tekrar göster" denen kart bu oturumun sonuna eklenir.
    setQueue(known ? rest : [...rest, { ...card, known_streak: 0 }]);
    try {
      let r: { learned: boolean };
      if (offline) {
        r = await reviewOffline(id, card, known);
        setOffline((o) => (o ? { ...o, pending: o.pending + 1 } : o));
      } else {
        try {
          r = await api.reviewCard(card.id, known);
          await applyLocal(id, card, known);
        } catch (err) {
          if (!(err instanceof NetworkError)) throw err;
          // Bağlantı oturum ortasında koptu.
          r = await reviewOffline(id, card, known);
          setOffline({ savedAt: null, pending: (await pendingReviews()).length });
        }
      }
      setDone((d) => ({
        known: d.known + (known ? 1 : 0),
        again: d.again + (known ? 0 : 1),
        learned: d.learned + (r.learned ? 1 : 0),
      }));
      if (r.learned) setNote(`"${card.front}" öğrenildi: üst üste 3 kez bildin.`);
      if (!rest.length && known) scheduleNextReminder();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Kaydedilemedi.');
    }
  }

  // Çevrimdışıyken ve konu seçiliyken doğrudan çalışılır.
  const choosing = !offline && !chosen;
  const card = choosing ? undefined : queue?.[0];
  const finished = done.known;
  const total = finished + (queue?.length ?? 0);

  return (
    <Focus
      title="Flashcard"
      onClose={back}
      progress={card ? finished / total : undefined}
      right={
        card && (
          <T w="m" c={colors.muted}>
            {queue!.length} kart kaldı
          </T>
        )
      }
      footer={
        card &&
        (showBack ? (
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <Button title="Tekrar göster" tint="pembe" onPress={() => answer(false)} style={{ flex: 1 }} />
            <Button title="Biliyorum" tint="yesil" onPress={() => answer(true)} style={{ flex: 1 }} />
          </View>
        ) : (
          <Button title="Cevabı göster" onPress={() => setShowBack(true)} />
        ))
      }
    >
      <ErrorNote text={error ?? job.error} />
      {offline && (
        <Card tint="mavi" style={{ padding: 12, gap: 2 }}>
          <T s={14} w="m" c={tints.mavi.ink}>
            Çevrimdışı çalışıyorsun
          </T>
          <T s={13} c={colors.muted}>
            Cihazdaki kartlar gösteriliyor.{offline.pending ? ` ${offline.pending} tekrar internet gelince gönderilecek.` : ''}
          </T>
        </Card>
      )}
      {note && (
        <T s={14} c={tints.yesil.ink}>
          {note}
        </T>
      )}

      {!progress || !queue ? (
        !error && <Loading />
      ) : card ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={showBack ? 'Kartın ön yüzünü göster' : 'Cevabı göster'}
          onPress={() => setShowBack(!showBack)}
          style={[styles.card, { minHeight: 300, padding: 26, gap: 16, justifyContent: 'center', alignItems: 'center', borderRadius: 26 }, showBack && { backgroundColor: tints.yesil.bg, borderColor: tints.yesil.line }]}
        >
          {card.topic_title && <Tag tint={showBack ? 'yesil' : 'mor'} label={card.topic_title} />}
          <T s={showBack ? 16 : 22} w={showBack ? 'm' : 'b'} c={showBack ? colors.muted : colors.text} style={{ textAlign: 'center' }}>
            {card.front}
          </T>
          {showBack && (
            <>
              <T s={18} style={{ textAlign: 'center', lineHeight: 28 }}>
                {card.back}
              </T>
              {card.source && (
                <Pressable
                  accessibilityRole="link"
                  onPress={() => router.push({ pathname: '/kaynak/[docId]', params: { docId: card.source!.document_id, page: String(card.source!.page) } })}
                >
                  <T s={13} w="m" c={tints.yesil.ink}>
                    {card.source.file_name}, s. {card.source.page}
                  </T>
                </Pressable>
              )}
            </>
          )}
        </Pressable>
      ) : offline && progress.cards.total === 0 ? (
        <T>Bu ders için cihazda kayıtlı kart yok. İnternete bağlanıp bu ekranı bir kez açınca kartlar cihaza indirilir.</T>
      ) : choosing ? (
        <>
          {job.busy && <Preparing text="Seçtiğin konuların kartları yazılıyor." onLeave={back} />}
          <Card style={{ gap: 12 }}>
            <T s={17} w="b">
              Hangi kaynakların kartları?
            </T>
            <TopicPicker groups={groupBySource(course!)} selected={pick} onChange={setSelected} />
            <T s={14} c={colors.muted}>
              {pick.length === 0
                ? 'En az bir konu seç.'
                : [due ? `${due} kart tekrar bekliyor` : missing < stat.length ? 'Bekleyen kart yok' : null, missing ? `${missing} konunun kartı henüz yok` : null].filter(Boolean).join(' · ')}
            </T>
            <View style={styles.wrap}>
              {due > 0 && <Button title={`${due} kartı çalış`} icon="cards" tint="mavi" onPress={() => setChosen(pick)} />}
              {missing > 0 && !job.busy && (
                <Button title={`${missing} konu için kart oluştur`} icon="spark" kind={due ? 'soft' : 'primary'} tint="mavi" onPress={() => job.run({ topic_ids: pick })} />
              )}
            </View>
          </Card>
        </>
      ) : (
        <Card tint="yesil" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
          <T s={20} w="b">
            {done.known + done.again > 0 ? 'Bugünlük bu kadar!' : 'Bu seçimde bekleyen kart yok'}
          </T>
          {done.known + done.again > 0 && (
            <T style={{ textAlign: 'center' }}>
              {done.known} kez bildin, {done.again} kez tekrar istedin{done.learned ? `, ${done.learned} kart öğrenildi` : ''}.
            </T>
          )}
          <T s={14} c={colors.muted} style={{ textAlign: 'center' }}>
            {progress.cards.learned}/{progress.cards.total} kart öğrenildi. Bildiğin kartlar 1, 3 ve 7 gün sonra yeniden gelir; testte yanlış yaptığın konuların kartları ertesi güne eklenir.
          </T>
          <View style={[styles.wrap, { justifyContent: 'center' }]}>
            <Button title="Derse dön" tint="yesil" onPress={back} />
            {!offline && (
              <Button
                title="Kaynak seç, kart oluştur"
                kind="soft"
                tint="mavi"
                onPress={() => {
                  setSelected(chosen);
                  setChosen(null);
                }}
              />
            )}
          </View>
        </Card>
      )}
    </Focus>
  );
}
