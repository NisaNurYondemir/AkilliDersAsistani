import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { colors } from '../../../lib/theme';
import type { SummaryView } from '../../../lib/types';

export default function Ozet() {
  const { docId } = useLocalSearchParams<{ docId: string }>();
  const router = useRouter();
  const [view, setView] = useState<SummaryView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.summary(docId).then(setView).catch((e) => setError(e.message));
  }, [docId]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setView(await api.makeSummary(docId));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Özet çıkarılamadı.');
    } finally {
      setBusy(false);
    }
  }

  const openPage = (page: number) => router.push({ pathname: '/kaynak/[docId]', params: { docId, page: String(page) } });
  const s = view?.summary;

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/derslerim'))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Geri</Text>
      </Pressable>
      <Text style={styles.h1}>Özet</Text>
      {view && <Text style={styles.muted}>{view.file_name}</Text>}
      {error && <Text style={styles.error}>{error}</Text>}
      {!view && !error && <ActivityIndicator color={colors.primary} />}

      {view && (
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
          {!s ? (
            <Card>
              <Text style={styles.body}>Bu dosyanın kısa özetini, önemli noktalarını ve temel kavramlarını sayfa numaralarıyla çıkarabilirim.</Text>
              <Button title={busy ? 'Özet hazırlanıyor…' : 'Özet çıkar'} onPress={generate} busy={busy} />
            </Card>
          ) : (
            <>
              <Card>
                <Text style={styles.h2}>Kısaca</Text>
                <Text style={[styles.body, { lineHeight: 23 }]}>{s.summary}</Text>
              </Card>
              <Card>
                <Text style={styles.h2}>Önemli noktalar</Text>
                {s.key_points.map((k, i) => (
                  <Pressable key={i} onPress={() => openPage(k.page)}>
                    <Text style={styles.body}>
                      • {k.text} <Text style={{ color: colors.primary, fontSize: 13 }}>s. {k.page}</Text>
                    </Text>
                  </Pressable>
                ))}
              </Card>
              <Card>
                <Text style={styles.h2}>Temel kavramlar</Text>
                {s.concepts.map((c, i) => (
                  <Pressable key={i} onPress={() => openPage(c.page)} style={{ paddingVertical: 4 }}>
                    <View style={styles.row}>
                      <Text style={[styles.body, { fontWeight: '600', flex: 1 }]}>{c.name}</Text>
                      <Text style={{ color: colors.primary, fontSize: 13 }}>s. {c.page} ›</Text>
                    </View>
                    <Text style={styles.muted}>{c.definition}</Text>
                  </Pressable>
                ))}
              </Card>
              <Button title="Özeti yeniden çıkar" kind="secondary" onPress={generate} busy={busy} />
            </>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}
