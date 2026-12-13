import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Image, Pressable, ScrollView, Text, View, useWindowDimensions } from 'react-native';

import { Button, Card, Screen, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { colors } from '../../../lib/theme';
import type { PageView } from '../../../lib/types';

export default function Kaynak() {
  const params = useLocalSearchParams<{ docId: string; page: string; quote?: string }>();
  const router = useRouter();
  const { width } = useWindowDimensions();
  const [page, setPage] = useState(Number(params.page) || 1);
  const [view, setView] = useState<PageView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ratio, setRatio] = useState(1.414);
  const quote = page === Number(params.page) ? params.quote : undefined;

  const load = useCallback(async () => {
    setError(null);
    setView(null);
    try {
      const v = await api.page(params.docId, page, quote);
      setView(v);
      if (v.image) Image.getSize(v.image, (w, h) => setRatio(h / w), () => {});
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sayfa açılamadı.');
    }
  }, [params.docId, page, quote]);

  useEffect(() => {
    load();
  }, [load]);

  const imgWidth = Math.min(width - 32, 720);

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/derslerim'))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Geri</Text>
      </Pressable>
      <Text style={styles.h2} numberOfLines={1}>
        {view?.file_name ?? ''}
      </Text>
      <View style={styles.row}>
        <View style={{ width: 110 }}>
          <Button title="‹ Önceki" kind="secondary" onPress={() => setPage(page - 1)} disabled={page <= 1} />
        </View>
        <Text style={styles.body}>
          Sayfa {page}
          {view ? ` / ${view.page_count}` : ''}
        </Text>
        <View style={{ width: 110 }}>
          <Button title="Sonraki ›" kind="secondary" onPress={() => setPage(page + 1)} disabled={!view || page >= view.page_count} />
        </View>
      </View>

      {error && <Text style={styles.error}>{error}</Text>}
      {!view && !error && <ActivityIndicator style={{ marginTop: 24 }} />}

      {view && (
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
          {quote && (
            <Card style={{ backgroundColor: '#FFF8D6', borderColor: '#F0DB7A' }}>
              <Text style={styles.muted}>Cevapta kullanılan kısım{view.highlighted ? ' (sayfada sarıyla işaretli)' : ''}</Text>
              <Text style={styles.body}>"{quote}"</Text>
            </Card>
          )}
          {view.ocr && (
            <Text style={styles.muted}>Bu sayfa taranmış; metni otomatik okundu (OCR), küçük okuma hataları olabilir.</Text>
          )}
          {view.image ? (
            <Image
              source={{ uri: view.image }}
              style={{ width: imgWidth, height: imgWidth * ratio, alignSelf: 'center', borderWidth: 1, borderColor: colors.border }}
              resizeMode="contain"
              accessibilityLabel={`${view.file_name} sayfa ${view.page}`}
            />
          ) : (
            <Card>
              <Text style={styles.body}>{view.text || 'Bu sayfada metin yok.'}</Text>
            </Card>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}
