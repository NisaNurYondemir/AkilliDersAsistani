import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Button, Card, ErrorNote, Focus, Loading, T, Tag, styles } from '../../../../components/ui';
import { NetworkError, api } from '../../../../lib/api';
import { applyLocal, cachedCards, dueNow, pendingReviews, refreshCards, reviewOffline } from '../../../../lib/offline';
import { scheduleNextReminder } from '../../../../lib/reminders';
import { useBack } from '../../../../lib/nav';
import { colors, tints } from '../../../../lib/theme';
import type { CourseProgress, OfflineCard } from '../../../../lib/types';

export default function Kartlar() {
  const { id, topics } = useLocalSearchParams<{ id: string; topics?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const topicIds = topics ? topics.split(',') : undefined;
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
      setProgress(await api.progress(id));
      setQueue(dueNow(cards, topicIds));
      setOffline(null);
      setShowBack(false);
    } catch (e) {
      if (!(e instanceof NetworkError)) {
        setError(e instanceof Error ? e.message : 'Kartlar yüklenemedi.');
        return;
      }
      // İnternet yok: cihazda saklanan kartlarla devam et.
      const { cards, savedAt } = await cachedCards(id);
      const due = dueNow(cards, topicIds);
      setOffline({ savedAt, pending: (await pendingReviews()).length });
      setProgress({ topics: [], weak: [], cards: { total: cards.length, learned: 0, due: due.length, running: false, error: null } });
      setQueue(due);
      setShowBack(false);
    }
    // topics dizgesi değişmedikçe yeniden yükleme
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, topics]);

  useEffect(() => {
    load();
  }, [load]);

  // Kartlar hazırlanırken birkaç saniyede bir yenile.
  const running = !!progress?.cards.running;
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [running, load]);

  async function generate() {
    setError(null);
    try {
      const r = await api.generateCards(id);
      if (!r.started && r.message) setNote(r.message);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Kartlar oluşturulamadı.');
    }
  }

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

  const card = queue?.[0];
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
      <ErrorNote text={error} />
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
      ) : progress.cards.total === 0 ? (
        offline ? (
          <T>Bu ders için cihazda kayıtlı kart yok. İnternete bağlanıp bu ekranı bir kez açınca kartlar cihaza indirilir.</T>
        ) : running ? (
          <Loading text="Her konu için kartlar yazılıyor. Bu birkaç dakika sürebilir; bu ekrandan çıkabilirsin." />
        ) : (
          <Card tint="mavi" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
            <T s={18} w="b" style={{ textAlign: 'center' }}>
              {progress.cards.error ? 'Kartlar hazırlanamadı' : 'Bu dersin kartlarını hazırlayalım'}
            </T>
            <T c={colors.muted} style={{ textAlign: 'center' }}>
              {progress.cards.error ?? 'Her konudan 4-7 kart çıkar. Bildiklerin seyrek, zorlandıkların sık gelir.'}
            </T>
            <Button title={progress.cards.error ? 'Tekrar dene' : 'Kartları oluştur'} onPress={generate} />
          </Card>
        )
      ) : (
        <Card tint="yesil" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
          <T s={20} w="b">
            {done.known + done.again > 0 ? 'Bugünlük bu kadar!' : 'Şu an bekleyen kart yok'}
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
            {!offline && !running && <Button title="Yeni konular için kart" kind="plain" onPress={generate} />}
          </View>
        </Card>
      )}
    </Focus>
  );
}
