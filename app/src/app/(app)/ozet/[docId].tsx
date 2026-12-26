import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Accordion, Button, Card, ConfirmLink, ErrorNote, Extra, Focus, Loading, T, styles } from '../../../components/ui';
import { api } from '../../../lib/api';
import { message, useBack } from '../../../lib/nav';
import { colors, tints } from '../../../lib/theme';
import { LENGTHS, type SummaryView } from '../../../lib/types';

export default function Ozet() {
  // Dosya adı eski sürümle aynı kalsın diye parametre docId; değeri özetin kimliği.
  const { docId: ozetId } = useLocalSearchParams<{ docId: string }>();
  const router = useRouter();
  const [view, setView] = useState<SummaryView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const back = useBack(view?.course_id);

  useEffect(() => {
    api.summary(ozetId).then(setView).catch((e) => setError(message(e, 'Özet açılamadı.')));
  }, [ozetId]);

  if (!view) {
    return (
      <Focus title="Konu özeti" onClose={back}>
        {error ? <ErrorNote text={error} /> : <Loading />}
      </Focus>
    );
  }

  const s = view.summary;
  const many = view.documents.length > 1;
  const name = (id: string) => view.documents.find((d) => d.id === id)?.file_name ?? '';
  const PageLink = ({ at }: { at: { document_id: string; page: number } }) => (
    <Pressable accessibilityRole="link" hitSlop={6} onPress={() => router.push({ pathname: '/kaynak/[docId]', params: { docId: at.document_id, page: String(at.page) } })}>
      <T s={13} w="m" c={tints.mavi.ink} numberOfLines={1} style={{ maxWidth: 220 }}>
        {many ? `${name(at.document_id)}, ` : ''}s. {at.page}
      </T>
    </Pressable>
  );

  return (
    <Focus title={`${LENGTHS.find((l) => l.id === view.length)!.label} özet`} onClose={back} maxWidth={760}>
      <ErrorNote text={error} />
      <Card tint="mor">
        {!!s.course && (
          <T s={18} w="b" c={tints.mor.ink}>
            {s.course}
          </T>
        )}
        <T style={{ lineHeight: 24 }}>{s.summary}</T>
        <T s={13} c={colors.muted}>
          {view.documents.map((d) => d.file_name).join(' · ')}
        </T>
      </Card>
      {s.sections.map((x, i) => (
        <Accordion key={i} title={x.title} subtitle={many ? name(x.document_id) : `Sayfa ${x.page}`} initial={i === 0}>
          <T style={{ lineHeight: 24 }}>{x.text}</T>
          <PageLink at={x} />
          <Extra text={x.extra} />
        </Accordion>
      ))}
      <Accordion title="Önemli noktalar" subtitle={`${s.key_points.length} nokta`}>
        {s.key_points.map((k, i) => (
          <View key={i} style={{ gap: 2 }}>
            <T>• {k.text}</T>
            <PageLink at={k} />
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
              <PageLink at={c} />
            </View>
            <T s={14} c={colors.muted}>
              {c.definition}
            </T>
          </View>
        ))}
      </Accordion>
      <View style={[styles.wrap, { alignItems: 'center', justifyContent: 'space-between' }]}>
        <Button
          title="Başka uzunlukta çıkar"
          icon="refresh"
          kind="soft"
          small
          onPress={() => router.push({ pathname: '/ders/[id]/ozetler', params: { id: view.course_id, docs: view.documents.map((d) => d.id).join(',') } })}
        />
        <ConfirmLink
          label="Özeti sil"
          question="Özet silinsin mi?"
          onConfirm={async () => {
            try {
              await api.deleteSummary(view.id);
              back();
            } catch (e) {
              setError(message(e, 'Silinemedi.'));
            }
          }}
        />
      </View>
    </Focus>
  );
}
