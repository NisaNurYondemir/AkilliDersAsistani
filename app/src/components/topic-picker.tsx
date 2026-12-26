import { Pressable, View } from 'react-native';

import { colors } from '../lib/theme';
import type { CourseDetail, Topic } from '../lib/types';
import { Accordion, Checkbox, T, styles } from './ui';

export type SourceGroup = { id: string; name: string; topics: Topic[] };

/** Konuları geldikleri kaynağa göre gruplar. */
export function groupBySource(course: Pick<CourseDetail, 'documents' | 'topics'>): SourceGroup[] {
  return course.documents
    .map((d) => ({ id: d.id, name: d.file_name, topics: course.topics.filter((t) => t.document_id === d.id) }))
    .filter((g) => g.topics.length > 0);
}

/** Kaynak kaynak konu seçimi: kaynağın kutusu bütün konularını, "Hepsini seç" bütün kaynakları seçer. */
export function TopicPicker({ groups, selected, onChange }: { groups: SourceGroup[]; selected: string[]; onChange: (ids: string[]) => void }) {
  const on = new Set(selected);
  const all = groups.flatMap((g) => g.topics.map((t) => t.id));
  const state = (ids: string[]) => {
    const n = ids.filter((i) => on.has(i)).length;
    return n === 0 ? 'off' : n === ids.length ? 'on' : 'some';
  };
  const toggle = (ids: string[]) =>
    onChange(state(ids) === 'on' ? selected.filter((i) => !ids.includes(i)) : [...new Set([...selected, ...ids])]);

  if (!groups.length) return <T c={colors.muted}>Kaynak yükleyince konular burada görünür.</T>;
  return (
    <View style={{ gap: 4 }}>
      <Pressable onPress={() => toggle(all)} style={[styles.row, { paddingHorizontal: 10, paddingVertical: 8 }]}>
        <Checkbox state={state(all)} label="Hepsini seç" onPress={() => toggle(all)} />
        <T w="m" style={{ flex: 1 }}>
          Hepsini seç
        </T>
        <T s={13} c={colors.muted}>
          {all.filter((i) => on.has(i)).length}/{all.length} konu
        </T>
      </Pressable>
      {groups.map((g) => {
        const ids = g.topics.map((t) => t.id);
        return (
          <View key={g.id} style={{ borderTopWidth: 1, borderTopColor: colors.border }}>
            <Accordion
              bare
              title={g.name}
              subtitle={`${ids.filter((i) => on.has(i)).length}/${ids.length} konu seçili`}
              left={<Checkbox state={state(ids)} label={`${g.name}: tüm konular`} onPress={() => toggle(ids)} />}
            >
              {g.topics.map((t) => (
                <Pressable key={t.id} onPress={() => toggle([t.id])} style={[styles.row, { paddingLeft: 26 }]}>
                  <Checkbox state={on.has(t.id) ? 'on' : 'off'} label={t.title} onPress={() => toggle([t.id])} />
                  <T s={14} style={{ flex: 1 }}>
                    {t.title}
                  </T>
                </Pressable>
              ))}
            </Accordion>
          </View>
        );
      })}
    </View>
  );
}
