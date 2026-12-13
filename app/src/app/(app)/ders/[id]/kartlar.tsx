import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../../components/ui';
import { NetworkError, api } from '../../../../lib/api';
import { applyLocal, cachedCards, dueNow, pendingReviews, refreshCards, reviewOffline } from '../../../../lib/offline';
import { scheduleNextReminder } from '../../../../lib/reminders';
import { colors } from '../../../../lib/theme';
import type { CourseProgress, OfflineCard } from '../../../../lib/types';

const GREEN = '#1E7D3A';

export default function Kartlar() {
  const { id, topics } = useLocalSearchParams<{ id: string; topics?: string }>();
  const router = useRouter();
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

  const back = () => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }));
  const card = queue?.[0];

  return (
    <Screen>
      <View style={styles.row}>
        <Pressable onPress={back}>
          <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Ders</Text>
        </Pressable>
        {queue && queue.length > 0 && <Text style={styles.muted}>{queue.length} kart kaldı</Text>}
      </View>
      <Text style={styles.h1}>Flashcard</Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {offline && (
        <View style={{ backgroundColor: '#FFF4DC', borderRadius: 8, padding: 10, gap: 2 }}>
          <Text style={{ color: '#7A5200', fontWeight: '600', fontSize: 14 }}>Çevrimdışı çalışıyorsun</Text>
          <Text style={{ color: '#7A5200', fontSize: 13 }}>
            Cihazdaki kartlar gösteriliyor.
            {offline.pending ? ` ${offline.pending} tekrar internet gelince gönderilecek.` : ''}
          </Text>
        </View>
      )}
      {note && <Text style={{ color: GREEN, fontSize: 14 }}>{note}</Text>}

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        {!progress || !queue ? (
          !error && <ActivityIndicator color={colors.primary} />
        ) : card ? (
          <>
            <Card style={{ minHeight: 220, justifyContent: 'center' }}>
              {card.topic_title && <Text style={styles.muted}>{card.topic_title}</Text>}
              <Text style={[styles.body, { fontSize: 20, fontWeight: '600', lineHeight: 28 }]}>{card.front}</Text>
              {showBack && (
                <View style={{ gap: 8, marginTop: 8, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.border }}>
                  <Text style={[styles.body, { fontSize: 16, lineHeight: 23 }]}>{card.back}</Text>
                  {card.source && (
                    <Pressable
                      onPress={() =>
                        router.push({
                          pathname: '/kaynak/[docId]',
                          params: { docId: card.source!.document_id, page: String(card.source!.page) },
                        })
                      }
                    >
                      <Text style={{ color: colors.primary, fontSize: 14 }}>
                        Kaynak: {card.source.file_name}, sayfa {card.source.page} ›
                      </Text>
                    </Pressable>
                  )}
                </View>
              )}
            </Card>
            {showBack ? (
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <View style={{ flex: 1 }}>
                  <Button title="Tekrar göster" kind="secondary" onPress={() => answer(false)} />
                </View>
                <View style={{ flex: 1 }}>
                  <Button title="Biliyorum" onPress={() => answer(true)} />
                </View>
              </View>
            ) : (
              <Button title="Cevabı göster" onPress={() => setShowBack(true)} />
            )}
            <Text style={[styles.muted, { textAlign: 'center' }]}>
              Üst üste 3 kez "Biliyorum" dediğin kart öğrenilmiş sayılır.
            </Text>
          </>
        ) : progress.cards.total === 0 ? (
          <Card>
            {offline ? (
              <Text style={styles.body}>Bu ders için cihazda kayıtlı kart yok. İnternete bağlanıp ekranı bir kez açınca kartlar cihaza indirilir.</Text>
            ) : running ? (
              <>
                <ActivityIndicator color={colors.primary} />
                <Text style={styles.body}>Kartlar hazırlanıyor. Her konu için 5-8 kart yazılıyor, birkaç dakika sürebilir.</Text>
              </>
            ) : (
              <>
                <Text style={styles.body}>
                  {progress.cards.error
                    ? `Kartlar hazırlanamadı: ${progress.cards.error}`
                    : 'Bu derste henüz kart yok. Her konu için yüklediğin materyalden kartlar hazırlanır.'}
                </Text>
                <Button title={progress.cards.error ? 'Tekrar dene' : 'Kartları oluştur'} onPress={generate} />
              </>
            )}
          </Card>
        ) : (
          <Card>
            <Text style={styles.h2}>{done.known + done.again > 0 ? 'Bugünlük bu kadar!' : 'Şu an tekrar bekleyen kart yok.'}</Text>
            {done.known + done.again > 0 && (
              <Text style={styles.body}>
                {done.known} kez bildin, {done.again} kez tekrar istedin{done.learned ? `, ${done.learned} kart öğrenildi` : ''}.
              </Text>
            )}
            <Text style={styles.muted}>
              Toplam {progress.cards.total} kart, {progress.cards.learned} tanesi öğrenildi. Bildiğin kartlar 1, 3 ve 7 gün sonra yeniden
              gelir; testte yanlış yaptığın konuların kartları ertesi gün tekrar listene eklenir.
            </Text>
            {offline ? null : running ? (
              <Text style={styles.muted}>Yeni konular için kartlar hazırlanıyor…</Text>
            ) : (
              <Button title="Yeni konular için kart oluştur" kind="secondary" onPress={generate} />
            )}
            <Button title="Derse dön" onPress={back} />
          </Card>
        )}
      </ScrollView>
    </Screen>
  );
}
