import { useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Image, View, useWindowDimensions } from 'react-native';

import { Card, ErrorNote, Focus, IconButton, Loading, T, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { useBack } from '../../../lib/nav';
import { colors } from '../../../lib/theme';
import type { PageView } from '../../../lib/types';

export default function Kaynak() {
  const params = useLocalSearchParams<{ docId: string; page: string; quote?: string }>();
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

  const back = useBack(view?.course_id);
  const imgWidth = Math.min(width - 32, 760);

  return (
    <Focus
      title={view?.file_name ?? 'Kaynak'}
      onClose={back}
      maxWidth={760}
      right={
        <View style={[styles.row, { gap: 6 }]}>
          <IconButton icon="back" label="Önceki sayfa" onPress={() => setPage(page - 1)} disabled={page <= 1} />
          <T s={14} w="m" style={{ minWidth: 44, textAlign: 'center' }}>
            {page}
            {view ? `/${view.page_count}` : ''}
          </T>
          <IconButton icon="next" label="Sonraki sayfa" onPress={() => setPage(page + 1)} disabled={!view || page >= view.page_count} />
        </View>
      }
    >
      <ErrorNote text={error} />
      {!view && !error && <Loading />}
      {view && (
        <>
          {quote && (
            <View style={{ backgroundColor: '#FFFBE6', borderRadius: 14, padding: 12 }}>
              <T s={13} c={colors.muted}>
                Cevapta kullanılan kısım{view.highlighted ? ' (sayfada işaretli)' : ''}
              </T>
              <T>“{quote}”</T>
            </View>
          )}
          {view.ocr && (
            <T s={13} c={colors.muted}>
              Bu sayfa taranmış; metni otomatik okundu, küçük okuma hataları olabilir.
            </T>
          )}
          {view.image ? (
            <Image
              source={{ uri: view.image }}
              style={{ width: imgWidth, height: imgWidth * ratio, alignSelf: 'center', borderRadius: 12, borderWidth: 1, borderColor: colors.border }}
              resizeMode="contain"
              accessibilityLabel={`${view.file_name} sayfa ${view.page}`}
            />
          ) : (
            <Card>
              <T style={{ lineHeight: 24 }}>{view.text || 'Bu sayfada metin yok.'}</T>
            </Card>
          )}
        </>
      )}
    </Focus>
  );
}
