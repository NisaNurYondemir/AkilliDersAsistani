import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Accordion, Button, Card, Chip, ErrorNote, Focus, Loading, T, Tag, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { message, useBack } from '../../../lib/nav';
import { colors, tints } from '../../../lib/theme';
import type { DocumentRow, SummaryView } from '../../../lib/types';

export default function Ozet() {
  const { docId } = useLocalSearchParams<{ docId: string }>();
  const router = useRouter();
  const [view, setView] = useState<SummaryView | null>(null);
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const back = useBack(view?.course_id);

  useEffect(() => {
    setView(null);
    setError(null);
    api
      .summary(docId)
      .then((v) => {
        setView(v);
        return api.course(v.course_id).then((c) => setDocs(c.documents.filter((d) => d.status === 'hazir')));
      })
      .catch((e) => setError(e.message));
  }, [docId]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setView(await api.makeSummary(docId));
    } catch (e) {
      setError(message(e, 'Özet çıkarılamadı.'));
    } finally {
      setBusy(false);
    }
  }

  const openPage = (page: number) => router.push({ pathname: '/kaynak/[docId]', params: { docId, page: String(page) } });
  const PageLink = ({ page }: { page: number }) => (
    <Pressable accessibilityRole="link" onPress={() => openPage(page)} hitSlop={6}>
      <T s={13} w="m" c={tints.mavi.ink}>
        s. {page}
      </T>
    </Pressable>
  );
  const s = view?.summary;

  return (
    <Focus title="Konu özetleri" onClose={back} maxWidth={760}>
      {docs.length > 1 && (
        <View style={styles.wrap}>
          {docs.map((d) => (
            <Chip key={d.id} label={d.file_name} active={d.id === docId} onPress={() => router.setParams({ docId: d.id })} />
          ))}
        </View>
      )}
      <ErrorNote text={error} />
      {busy ? (
        <Loading text="Kaynak okunuyor, konu konu özetleniyor. Bu bir dakikaya kadar sürebilir." />
      ) : !view ? (
        !error && <Loading />
      ) : !s ? (
        <Card tint="mor" style={{ alignItems: 'center', padding: 28, gap: 14 }}>
          <T s={18} w="b" style={{ textAlign: 'center' }}>
            {view.file_name}
          </T>
          <T c={colors.muted} style={{ textAlign: 'center' }}>
            Her konunun özeti sayfa numarasıyla gelir. Kaynakta olmayan ek açıklamalar ayrı renkte gösterilir.
          </T>
          <Button title="Özet çıkar" icon="spark" onPress={generate} />
        </Card>
      ) : (
        <>
          <Card tint="mor">
            {!!s.course && (
              <T s={18} w="b" c={tints.mor.ink}>
                {s.course}
              </T>
            )}
            <T style={{ lineHeight: 24 }}>{s.summary}</T>
          </Card>
          {s.sections?.map((x, i) => (
            <Accordion key={i} title={x.title} subtitle={`Sayfa ${x.page}`} initial={i === 0}>
              <T style={{ lineHeight: 24 }}>{x.text}</T>
              <PageLink page={x.page} />
              {!!x.extra && (
                <View style={{ backgroundColor: tints.yesil.bg, borderRadius: 14, padding: 12, gap: 6, alignItems: 'flex-start' }}>
                  <Tag tint="yesil" label="Genel bilgi, kaynağında yok" />
                  <T style={{ lineHeight: 23 }}>{x.extra}</T>
                </View>
              )}
            </Accordion>
          ))}
          <Accordion title="Önemli noktalar" subtitle={`${s.key_points.length} nokta`}>
            {s.key_points.map((k, i) => (
              <View key={i} style={[styles.row, { alignItems: 'flex-start' }]}>
                <T style={{ flex: 1 }}>• {k.text}</T>
                <PageLink page={k.page} />
              </View>
            ))}
          </Accordion>
          <Accordion title="Temel kavramlar" subtitle={`${s.concepts.length} kavram`}>
            {s.concepts.map((c, i) => (
              <View key={i} style={{ gap: 2 }}>
                <View style={styles.row}>
                  <T w="m" style={{ flex: 1 }}>
                    {c.name}
                  </T>
                  <PageLink page={c.page} />
                </View>
                <T s={14} c={colors.muted}>
                  {c.definition}
                </T>
              </View>
            ))}
          </Accordion>
          <Button title="Özeti yeniden çıkar" icon="refresh" kind="plain" small onPress={generate} />
        </>
      )}
    </Focus>
  );
}
