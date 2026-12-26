import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Icon } from '../../../../components/icon';
import { Preparing } from '../../../../components/jobs';
import { Button, Card, Checkbox, Choice, ErrorNote, Focus, Loading, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { useJob } from '../../../../lib/jobs';
import { message, useBack } from '../../../../lib/nav';
import { colors } from '../../../../lib/theme';
import { type DocumentRow, LENGTHS, type Length, type SummaryInfo } from '../../../../lib/types';

/** Özetler: bir ya da daha çok kaynak seçilir, uzunluk seçilir, tek özet çıkar. */
export default function Ozetler() {
  const { id, docs: preset } = useLocalSearchParams<{ id: string; docs?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [docs, setDocs] = useState<DocumentRow[] | null>(null);
  const [list, setList] = useState<SummaryInfo[]>([]);
  const [selected, setSelected] = useState<string[]>(preset?.split(',') ?? []);
  const [length, setLength] = useState<Length>('orta');
  const [error, setError] = useState<string | null>(null);
  const open = (ozetId: string) => router.push({ pathname: '/ozet/[docId]', params: { docId: ozetId } });
  const job = useJob(id, 'ozet', (j) => open(j.result!.summary_id!));

  useFocusEffect(
    useCallback(() => {
      Promise.all([api.course(id), api.summaries(id)])
        .then(([c, s]) => {
          const ready = c.documents.filter((d) => d.status === 'hazir');
          setDocs(ready);
          setList(s);
          if (ready.length === 1) setSelected([ready[0].id]);
        })
        .catch((e) => setError(message(e, 'Özetler yüklenemedi.')));
    }, [id]),
  );

  const toggle = (d: string) => setSelected((s) => (s.includes(d) ? s.filter((x) => x !== d) : [...s, d]));
  const all = !!docs && docs.every((d) => selected.includes(d.id));

  return (
    <Focus title="Konu özetleri" onClose={back}>
      <ErrorNote text={error ?? job.error} />
      {!docs ? (
        !error && <Loading />
      ) : job.busy ? (
        <Preparing text="Kaynakların okunuyor, konu konu özetleniyor. Bir dakikaya kadar sürebilir." onLeave={back} />
      ) : (
        <Card style={{ gap: 14 }}>
          <T s={17} w="b">
            Hangi kaynaklar özetlensin?
          </T>
          <View style={{ gap: 10 }}>
            {docs.length > 1 && (
              <Pressable style={styles.row} onPress={() => setSelected(all ? [] : docs.map((d) => d.id))}>
                <Checkbox state={all ? 'on' : selected.length ? 'some' : 'off'} label="Hepsini seç" onPress={() => setSelected(all ? [] : docs.map((d) => d.id))} />
                <T w="m">Hepsini seç</T>
              </Pressable>
            )}
            {docs.map((d) => (
              <Pressable key={d.id} style={styles.row} onPress={() => toggle(d.id)}>
                <Checkbox state={selected.includes(d.id) ? 'on' : 'off'} label={d.file_name} onPress={() => toggle(d.id)} />
                <T numberOfLines={1} style={{ flex: 1 }}>
                  {d.file_name}
                </T>
              </Pressable>
            ))}
          </View>
          <Choice label="Uzunluk" options={LENGTHS} value={length} onChange={setLength} />
          <Button
            title={selected.length > 1 ? `${selected.length} kaynağın toplu özetini çıkar` : 'Özet çıkar'}
            icon="spark"
            disabled={!selected.length}
            onPress={() => job.run({ document_ids: selected, length })}
          />
        </Card>
      )}
      {list.length > 0 && (
        <T w="b" style={{ marginTop: 8 }}>
          Hazır özetlerin
        </T>
      )}
      {list.map((s) => (
        <Pressable key={s.id} accessibilityRole="link" onPress={() => open(s.id)} style={[styles.card, styles.row, { paddingVertical: 12 }]}>
          <View style={{ flex: 1, minWidth: 0 }}>
            <T w="m" numberOfLines={2}>
              {s.documents.map((d) => d.file_name).join(' · ')}
            </T>
            <T s={13} c={colors.muted}>
              {LENGTHS.find((l) => l.id === s.length)!.label} · {new Date(s.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })}
            </T>
          </View>
          <Icon name="next" size={16} color={colors.muted} />
        </Pressable>
      ))}
    </Focus>
  );
}
