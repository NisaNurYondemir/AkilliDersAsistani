import * as DocumentPicker from 'expo-document-picker';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, ConfirmLink, Screen, styles } from '../../../../components/ui';
import { ACCEPTED_TYPES, api } from '../../../../lib/api';
import { parseISODate } from '../../../../lib/dates';
import { refreshCards } from '../../../../lib/offline';
import { colors } from '../../../../lib/theme';
import {
  type Course,
  type CourseProgress,
  type DocumentRow,
  type Topic,
  levelColor,
  levelLabel,
  statusLabel,
} from '../../../../lib/types';

export default function DersPaneli() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [course, setCourse] = useState<Course | null>(null);
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [progress, setProgress] = useState<CourseProgress | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const detail = await api.course(id);
      setCourse(detail);
      setDocs(detail.documents);
      setTopics(detail.topics);
      setProgress(await api.progress(id));
      // Kartları internetsiz çalışmak için cihaza kaydet (sessizce).
      refreshCards(id).catch(() => {});
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ders yüklenemedi.');
    }
  }, [id]);

  // Test ya da kart ekranından dönünce başarı ve kart sayıları tazelensin.
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  // İşlenen dosya ya da hazırlanan kart varken birkaç saniyede bir durumu yenile.
  const processing = docs.some((d) => d.status !== 'hazir' && d.status !== 'hata') || !!progress?.cards.running;
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [processing, load]);

  async function pickAndUpload() {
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
      setError(e instanceof Error ? e.message : 'Yükleme başarısız.');
    } finally {
      setUploading(false);
      load();
    }
  }

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/derslerim'))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Derslerim</Text>
      </Pressable>
      <Text style={styles.h1}>{course?.name ?? ''}</Text>
      {course && (
        <View style={styles.row}>
          <Text style={styles.muted}>{course.exam_type === 'yks' ? 'YKS · 5 şıklı sorular' : 'Üniversite · 4 şıklı sorular'}</Text>
          <Pressable onPress={() => router.push({ pathname: '/ders/[id]/takvim', params: { id } })}>
            <Text style={{ color: colors.primary, fontSize: 14, fontWeight: '600' }}>{examLine(course.exam_date)}</Text>
          </Pressable>
        </View>
      )}
      {error && <Text style={styles.error}>{error}</Text>}

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        <Card>
          <View style={styles.row}>
            <Text style={styles.h2}>Dosyalar</Text>
          </View>
          {docs.length === 0 && (
            <Text style={styles.muted}>Ders slaytlarını veya PDF notlarını yükle. Taranmış PDF'ler de okunur. Sistem metni sayfa sayfa okuyup konulara ayırır.</Text>
          )}
          {docs.map((d) => (
            <View key={d.id} style={{ paddingVertical: 6, borderTopWidth: 1, borderTopColor: colors.border }}>
              <View style={styles.row}>
                <Text style={[styles.body, { flex: 1 }]} numberOfLines={1}>
                  {d.file_name}
                </Text>
                <Text style={{ color: d.status === 'hata' ? colors.danger : d.status === 'hazir' ? '#1E7D3A' : colors.muted, fontSize: 13 }}>
                  {statusLabel[d.status]}
                  {d.status === 'hazir' && d.page_count ? ` · ${d.page_count} sayfa` : ''}
                </Text>
              </View>
              {d.note && d.status !== 'hata' && <Text style={styles.muted}>{d.note}</Text>}
              {d.status === 'hazir' && (
                <Pressable onPress={() => router.push({ pathname: '/ozet/[docId]', params: { docId: d.id } })}>
                  <Text style={{ color: colors.primary, fontSize: 13 }}>Özet ve kavramlar ›</Text>
                </Pressable>
              )}
              {d.error && <Text style={styles.error}>{d.error}</Text>}
              {(d.status === 'hazir' || d.status === 'hata') && (
                <ConfirmLink
                  label="Dosyayı sil"
                  question="Dosya, konuları ve kartları silinsin mi?"
                  onConfirm={async () => {
                    try {
                      await api.deleteDocument(d.id);
                    } catch (e) {
                      setError(e instanceof Error ? e.message : 'Silinemedi.');
                    }
                    await load();
                  }}
                />
              )}
            </View>
          ))}
          <Button title="PDF veya PPTX yükle" onPress={pickAndUpload} busy={uploading} />
        </Card>

        <Card>
          <View style={styles.row}>
            <Text style={styles.h2}>Konular</Text>
            {topics.length > 0 && (
              <Pressable onPress={() => router.push({ pathname: '/ders/[id]/ilerleme', params: { id } })}>
                <Text style={{ color: colors.primary, fontSize: 14 }}>İlerleme ›</Text>
              </Pressable>
            )}
          </View>
          {topics.length === 0 ? (
            <Text style={styles.muted}>Dosya işlendikten sonra konu başlıkları burada görünür.</Text>
          ) : (
            topics.map((t, i) => {
              const p = progress?.topics.find((x) => x.id === t.id);
              return (
                <View key={t.id} style={styles.row}>
                  <Text style={[styles.body, { flex: 1 }]}>
                    {i + 1}. {t.title}
                  </Text>
                  {p?.level ? (
                    <Text style={{ color: levelColor[p.level], fontSize: 13, fontWeight: '600' }}>
                      {levelLabel[p.level]} · %{p.accuracy}
                    </Text>
                  ) : null}
                </View>
              );
            })
          )}
          {!!progress?.weak.length && (
            <Button
              title={`Zayıf konulardan test (${progress.weak.length} konu)`}
              kind="secondary"
              onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id, weak: '1' } })}
            />
          )}
        </Card>

        <Card>
          <Text style={styles.h2}>Çalış</Text>
          <Button
            title="Soru sor"
            onPress={() => router.push({ pathname: '/ders/[id]/sor', params: { id } })}
            disabled={!docs.some((d) => d.status === 'hazir')}
          />
          <Button
            title="Test çöz"
            kind="secondary"
            onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id } })}
            disabled={!docs.some((d) => d.status === 'hazir')}
          />
          <Button
            title={progress?.cards.due ? `Flashcard çalış (${progress.cards.due} kart)` : 'Flashcard çalış'}
            kind="secondary"
            onPress={() => router.push({ pathname: '/ders/[id]/kartlar', params: { id } })}
            disabled={!docs.some((d) => d.status === 'hazir')}
          />
          {progress && <Text style={styles.muted}>{cardsLine(progress)}</Text>}
          <Button
            title="Açık uçlu soru"
            kind="secondary"
            onPress={() => router.push({ pathname: '/ders/[id]/acik', params: { id } })}
            disabled={!docs.some((d) => d.status === 'hazir')}
          />
        </Card>

        <Card>
          <Text style={styles.h2}>Planla ve takip et</Text>
          <Button title="Çalışma takvimi" kind="secondary" onPress={() => router.push({ pathname: '/ders/[id]/takvim', params: { id } })} />
          <Button title="İlerleme ve haftalık özet" kind="secondary" onPress={() => router.push({ pathname: '/ders/[id]/ilerleme', params: { id } })} />
          <Button
            title="Kavram haritası"
            kind="secondary"
            onPress={() => router.push({ pathname: '/ders/[id]/harita', params: { id } })}
            disabled={topics.length < 2}
          />
        </Card>
        <View style={{ alignItems: 'center', marginTop: 8 }}>
          <ConfirmLink
            label="Dersi sil"
            question="Ders ve tüm dosyaları, testleri, kartları silinsin mi?"
            onConfirm={async () => {
              try {
                await api.deleteCourse(id);
                router.replace('/derslerim');
              } catch (e) {
                setError(e instanceof Error ? e.message : 'Silinemedi.');
              }
            }}
          />
        </View>
      </ScrollView>
    </Screen>
  );
}

function cardsLine(p: CourseProgress) {
  if (p.cards.running) return 'Flashcard\'lar hazırlanıyor…';
  if (p.cards.error) return `Flashcard'lar hazırlanamadı: ${p.cards.error}`;
  if (!p.cards.total) return 'Dosya işlendikten sonra her konu için flashcard\'lar otomatik hazırlanır.';
  return `${p.cards.total} kart · ${p.cards.learned} öğrenildi · ${p.cards.due} kart tekrar bekliyor`;
}

function examLine(exam?: string | null) {
  if (!exam) return 'Sınav tarihi ekle ›';
  const today = new Date();
  today.setHours(12, 0, 0, 0);
  const days = Math.round((parseISODate(exam).getTime() - today.getTime()) / 86_400_000);
  if (days < 0) return 'Sınav geçti · Takvim ›';
  if (days === 0) return 'Sınav bugün!';
  return `Sınava ${days} gün ›`;
}
