import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { Pressable, View, useWindowDimensions } from 'react-native';

import { Icon } from '../../../../components/icon';
import { Preparing } from '../../../../components/jobs';
import { TopicPicker, groupBySource } from '../../../../components/topic-picker';
import { Accordion, Button, Card, ErrorNote, Focus, Loading, T, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { useJob } from '../../../../lib/jobs';
import { message, useBack } from '../../../../lib/nav';
import { type Tint, colors, tints } from '../../../../lib/theme';
import type { ConceptMap, CourseDetail, MapTopic } from '../../../../lib/types';

const TINTS: Tint[] = ['mor', 'mavi', 'yesil', 'pembe'];

export default function Harita() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const back = useBack(id);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [map, setMap] = useState<ConceptMap | null>(null);
  const [selected, setSelected] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.course(id), api.conceptMap(id)])
      .then(([c, v]) => {
        setCourse(c);
        setMap(v.map);
        setSelected((s) => s ?? c.topics.map((t) => t.id));
      })
      .catch((e) => setError(message(e, 'Harita yüklenemedi.')));
  }, [id]);
  useFocusEffect(load);

  const job = useJob(id, 'harita', load);
  const groups = useMemo(() => (course ? groupBySource(course) : []), [course]);

  return (
    <Focus title="Kavram haritası" onClose={back} maxWidth={960}>
      <ErrorNote text={error ?? job.error} />
      {!course || !selected ? (
        !error && <Loading />
      ) : (
        <>
          {job.busy ? (
            <Preparing text="Konular ana başlıklarda toplanıyor, aralarındaki bağlar çıkarılıyor." onLeave={back} />
          ) : map ? (
            <Tree map={map} courseId={id} courseName={course.name} />
          ) : (
            <Card tint="mavi">
              <T>Konuların ana başlıklarda nasıl toplandığını ve birbirine nasıl bağlandığını gör.</T>
            </Card>
          )}
          {!job.busy && (
            <Accordion title={map ? 'Haritayı yeniden çıkar' : 'Hangi konular haritada olsun?'} subtitle={`${selected.length}/${course.topics.length} konu seçili`} initial={!map}>
              <TopicPicker groups={groups} selected={selected} onChange={setSelected} />
              <Button title="Haritayı çıkar" icon="spark" tint="mavi" disabled={selected.length < 2} onPress={() => job.run({ topic_ids: selected })} />
            </Accordion>
          )}
        </>
      )}
    </Focus>
  );
}

/** Ders → ana başlık → konu → kavram. Kutular yan yana dizildiği için konu sayısı ne olursa olsun üst üste binmez. */
function Tree({ map, courseId, courseName }: { map: ConceptMap; courseId: string; courseName: string }) {
  const { width } = useWindowDimensions();
  const wide = width >= 760;
  const [open, setOpen] = useState<number[]>(map.groups.length > 1 ? [0] : map.groups.map((_, i) => i));
  const [picked, setPicked] = useState<string | null>(null);
  const all = open.length === map.groups.length;
  const total = map.groups.reduce((n, g) => n + g.topics.length, 0);

  return (
    <View style={{ gap: 12 }}>
      <View style={[styles.row, { flexWrap: 'wrap' }]}>
        <T s={13} c={colors.muted} style={{ flex: 1, minWidth: 180 }}>
          {map.groups.length} ana başlık, {total} konu. Bağlantılarını görmek için konuya dokun.
        </T>
        <Button title={all ? 'Hepsini kapat' : 'Hepsini aç'} kind="plain" small onPress={() => setOpen(all ? [] : map.groups.map((_, i) => i))} />
      </View>
      <View style={{ alignSelf: wide ? 'flex-start' : 'stretch', backgroundColor: colors.card, borderWidth: 1.5, borderColor: tints.mor.fill, borderRadius: 16, paddingVertical: 10, paddingHorizontal: 16 }}>
        <T s={17} w="b">
          {courseName}
        </T>
      </View>
      <View style={{ marginLeft: 14, borderLeftWidth: 2, borderLeftColor: colors.border, gap: 12 }}>
        {map.groups.map((g, i) => {
          const tint = TINTS[i % TINTS.length];
          const t = tints[tint];
          const on = open.includes(i);
          return (
            <View key={i} style={{ flexDirection: wide ? 'row' : 'column', alignItems: 'flex-start' }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', width: wide ? 250 : '100%' }}>
                <View style={{ width: 16, height: 2, backgroundColor: colors.border }} />
                <Pressable
                  accessibilityRole="button"
                  accessibilityState={{ expanded: on }}
                  onPress={() => setOpen(on ? open.filter((x) => x !== i) : [...open, i])}
                  style={[styles.row, { flex: 1, backgroundColor: t.bg, borderColor: t.fill, borderWidth: 1.5, borderRadius: 14, padding: 10, paddingHorizontal: 12 }]}
                >
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <T w="b" c={t.ink}>
                      {g.title}
                    </T>
                    <T s={12} c={colors.muted}>
                      {g.topics.length} konu
                    </T>
                  </View>
                  <View style={{ transform: [{ rotate: on ? (wide ? '180deg' : '270deg') : wide ? '0deg' : '90deg' }] }}>
                    <Icon name="next" size={15} color={t.ink} />
                  </View>
                </Pressable>
              </View>
              {on && (
                <View
                  style={[
                    { borderLeftWidth: 2, borderLeftColor: t.line, gap: 8, paddingVertical: 2 },
                    wide ? { flex: 1, minWidth: 0, marginLeft: 16 } : { alignSelf: 'stretch', marginLeft: 34, marginTop: 8 },
                  ]}
                >
                  {g.topics.map((x) => (
                    <TopicNode key={x.topic_id} topic={x} tint={tint} open={picked === x.topic_id} onPress={() => setPicked(picked === x.topic_id ? null : x.topic_id)} map={map} courseId={courseId} />
                  ))}
                </View>
              )}
            </View>
          );
        })}
      </View>
    </View>
  );
}

function TopicNode({ topic, tint, open, onPress, map, courseId }: { topic: MapTopic; tint: Tint; open: boolean; onPress: () => void; map: ConceptMap; courseId: string }) {
  const router = useRouter();
  const t = tints[tint];
  const title = (id: string) => map.groups.flatMap((g) => g.topics).find((x) => x.topic_id === id)?.title ?? '';
  const links = map.links.filter((l) => l.source === topic.topic_id || l.target === topic.topic_id);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-start' }}>
      <View style={{ width: 14, height: 2, marginTop: 20, backgroundColor: t.line }} />
      <View style={{ flex: 1, minWidth: 0, backgroundColor: open ? t.bg : colors.card, borderWidth: 1, borderColor: open ? t.fill : colors.border, borderRadius: 12 }}>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={onPress} style={{ padding: 10, gap: 4 }}>
          <T s={14} w="m">
            {topic.title}
          </T>
          {topic.concepts.length > 0 && (
            <T s={13} c={colors.muted}>
              {topic.concepts.join(' · ')}
            </T>
          )}
        </Pressable>
        {open && (
          <View style={{ padding: 10, paddingTop: 0, gap: 8 }}>
            {links.length === 0 && (
              <T s={13} c={colors.muted}>
                Bu konu için ayrı bir bağlantı yazılmamış.
              </T>
            )}
            {links.map((l, i) => (
              <T key={i} s={13}>
                <T s={13} w="m">
                  {title(l.source)}
                </T>
                <T s={13} c={t.ink}>
                  {'  '}
                  {l.label}
                  {'  →  '}
                </T>
                <T s={13} w="m">
                  {title(l.target)}
                </T>
              </T>
            ))}
            <View style={styles.wrap}>
              <Button title="Bu konudan test" icon="quiz" kind="soft" tint={tint} small onPress={() => router.push({ pathname: '/ders/[id]/test', params: { id: courseId, topics: topic.topic_id } })} />
              <Button title="Konuyu sor" icon="chat" kind="soft" tint={tint} small onPress={() => router.push({ pathname: '/ders/[id]/sor', params: { id: courseId, q: `${topic.title} konusunu anlat` } })} />
            </View>
          </View>
        )}
      </View>
    </View>
  );
}
