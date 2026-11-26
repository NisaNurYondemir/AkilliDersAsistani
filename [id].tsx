import * as DocumentPicker from 'expo-document-picker';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../../components/ui';
import { useSession } from '../../../lib/session';
import { supabase } from '../../../lib/supabase';
import { colors } from '../../../lib/theme';
import { type Course, type DocumentRow, type Topic, statusLabel } from '../../../lib/types';
import { ACCEPTED_TYPES, uploadDocument } from '../../../lib/upload';

export default function DersPaneli() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { session } = useSession();
  const [course, setCourse] = useState<Course | null>(null);
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [c, d, t] = await Promise.all([
      supabase.from('courses').select('id, name, exam_type, created_at').eq('id', id).single(),
      supabase
        .from('documents')
        .select('id, file_name, page_count, status, error, created_at')
        .eq('course_id', id)
        .order('created_at', { ascending: false }),
      supabase.from('topics').select('id, title, position').eq('course_id', id).order('position'),
    ]);
    if (c.error) setError(c.error.message);
    else setCourse(c.data as Course);
    if (d.data) setDocs(d.data as DocumentRow[]);
    if (t.data) setTopics(t.data as Topic[]);
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // İşlenen dosya varken birkaç saniyede bir durumu yenile.
  const processing = docs.some((d) => d.status !== 'hazir' && d.status !== 'hata');
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [processing, load]);

  async function pickAndUpload() {
    if (!session) return;
    setError(null);
    const result = await DocumentPicker.getDocumentAsync({ type: ACCEPTED_TYPES, multiple: true });
    if (result.canceled) return;
    setUploading(true);
    try {
      for (const asset of result.assets) {
        await uploadDocument(id, session.user.id, asset);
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
        <Text style={styles.muted}>{course.exam_type === 'yks' ? 'YKS · 5 şıklı sorular' : 'Üniversite · 4 şıklı sorular'}</Text>
      )}
      {error && <Text style={styles.error}>{error}</Text>}

      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
        <Card>
          <View style={styles.row}>
            <Text style={styles.h2}>Dosyalar</Text>
          </View>
          {docs.length === 0 && (
            <Text style={styles.muted}>Ders slaytlarını veya PDF notlarını yükle. Sistem metni sayfa sayfa okuyup konulara ayırır.</Text>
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
              {d.error && <Text style={styles.error}>{d.error}</Text>}
            </View>
          ))}
          <Button title="PDF veya PPTX yükle" onPress={pickAndUpload} busy={uploading} />
        </Card>

        <Card>
          <Text style={styles.h2}>Konular</Text>
          {topics.length === 0 ? (
            <Text style={styles.muted}>Dosya işlendikten sonra konu başlıkları burada görünür.</Text>
          ) : (
            topics.map((t, i) => (
              <Text key={t.id} style={styles.body}>
                {i + 1}. {t.title}
              </Text>
            ))
          )}
        </Card>

        <Card>
          <Text style={styles.h2}>Çalış</Text>
          <Text style={styles.muted}>Soru sor, test çöz ve flashcard çalış ekranları sonraki günlerde eklenecek.</Text>
        </Card>
      </ScrollView>
    </Screen>
  );
}
