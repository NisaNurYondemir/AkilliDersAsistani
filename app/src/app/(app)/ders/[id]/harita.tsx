import { useLocalSearchParams, useRouter } from 'expo-router';
import { type ComponentRef, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View, useWindowDimensions } from 'react-native';
import Svg, { G, Line, Rect, Text as SvgText } from 'react-native-svg';

import { Button, Card, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { colors } from '../../../../lib/theme';
import type { ConceptMapView, MapEdge, MapNode } from '../../../../lib/types';

type Placed = MapNode & { x: number; y: number; w: number; h: number; lines: string[] };

const FONT = 12;

/** Etiketi en fazla 18 karakterlik satırlara böler. */
function wrap(label: string, max = 18): string[] {
  const words = label.split(/\s+/);
  const lines: string[] = [];
  let line = '';
  for (const w of words) {
    if (line && (line + ' ' + w).length > max) {
      lines.push(line);
      line = w;
    } else line = line ? `${line} ${w}` : w;
  }
  if (line) lines.push(line);
  return lines.slice(0, 3);
}

/** Konular iç halkada, kavramlar bağlı oldukları konunun dışında yerleşir. */
function layout(nodes: MapNode[], edges: MapEdge[], size: number): Placed[] {
  const c = size / 2;
  const topics = nodes.filter((n) => n.kind === 'konu');
  const concepts = nodes.filter((n) => n.kind !== 'konu');
  const angle: Record<string, number> = {};
  topics.forEach((t, i) => (angle[t.id] = (2 * Math.PI * i) / Math.max(1, topics.length) - Math.PI / 2));
  const perTopic: Record<string, number> = {};
  const placed: Placed[] = [];
  const make = (n: MapNode, x: number, y: number): Placed => {
    const lines = wrap(n.label);
    const w = Math.max(...lines.map((l) => l.length)) * FONT * 0.6 + 18;
    const h = lines.length * (FONT + 3) + 12;
    return { ...n, x, y, w, h, lines };
  };
  const r1 = size * (topics.length > 6 ? 0.27 : 0.22);
  topics.forEach((t) => placed.push(make(t, c + r1 * Math.cos(angle[t.id]), c + r1 * Math.sin(angle[t.id]))));
  const r2 = size * 0.42;
  let free = 0;
  concepts.forEach((n) => {
    const link = edges.find((e) => (e.source === n.id && angle[e.target] !== undefined) || (e.target === n.id && angle[e.source] !== undefined));
    let a: number;
    if (link) {
      const t = angle[link.source] !== undefined ? link.source : link.target;
      const k = (perTopic[t] = (perTopic[t] ?? 0) + 1);
      const spread = (Math.PI / Math.max(3, topics.length)) * 0.8;
      a = angle[t] + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * spread * 0.6 - (k === 1 ? spread * 0.6 : 0);
    } else {
      a = (2 * Math.PI * free++) / Math.max(1, concepts.length) + Math.PI / 7;
    }
    placed.push(make(n, c + r2 * Math.cos(a), c + r2 * Math.sin(a)));
  });
  // Kenarlardan taşmasın.
  return placed.map((p) => ({
    ...p,
    x: Math.min(size - p.w / 2 - 4, Math.max(p.w / 2 + 4, p.x)),
    y: Math.min(size - p.h / 2 - 4, Math.max(p.h / 2 + 4, p.y)),
  }));
}

export default function Harita() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { width } = useWindowDimensions();
  const [view, setView] = useState<ConceptMapView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.conceptMap(id).then(setView).catch((e) => setError(e.message));
  }, [id]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setView(await api.makeConceptMap(id));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Harita oluşturulamadı.');
    } finally {
      setBusy(false);
    }
  }

  const size = Math.max(Math.min(width - 32, 720), 600);
  const scrolls = size > width - 32;
  const hScroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const map = view?.map;
  const placed = useMemo(() => (map ? layout(map.nodes, map.edges, size) : []), [map, size]);
  const byId = Object.fromEntries(placed.map((p) => [p.id, p]));

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Ders</Text>
      </Pressable>
      <Text style={styles.h1}>Kavram haritası</Text>
      <Text style={styles.muted}>Dersin konuları (mavi) ve önemli kavramları arasındaki bağlantılar.</Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {!view && !error && <ActivityIndicator color={colors.primary} />}

      {view && (
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 32 }}>
          {!map ? (
            <Card>
              <Text style={styles.body}>Bu ders için henüz kavram haritası yok. Yüklediğin materyalden çıkarılır, biraz sürebilir.</Text>
              <Button title="Kavram haritası oluştur" onPress={generate} busy={busy} />
            </Card>
          ) : (
            <>
              {scrolls && <Text style={styles.muted}>Haritanın tamamını görmek için yana kaydır.</Text>}
              <ScrollView
                ref={hScroll}
                horizontal
                contentContainerStyle={{ minWidth: size }}
                // Dar ekranda haritanın ortasından başla.
                onContentSizeChange={() => scrolls && hScroll.current?.scrollTo({ x: (size - (width - 32)) / 2, animated: false })}
              >
                <Svg width={size} height={size} accessibilityLabel="Kavram haritası">
                  {map.edges.map((e, i) => {
                    const a = byId[e.source];
                    const b = byId[e.target];
                    if (!a || !b) return null;
                    return <Line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#B9C3DA" strokeWidth={1.5} />;
                  })}
                  {map.edges.map((e, i) => {
                    const a = byId[e.source];
                    const b = byId[e.target];
                    if (!a || !b || !e.label) return null;
                    return (
                      <SvgText key={`l${i}`} x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 - 3} fontSize={10} fill={colors.muted} textAnchor="middle">
                        {e.label}
                      </SvgText>
                    );
                  })}
                  {placed.map((p) => {
                    const topic = p.kind === 'konu';
                    return (
                      <G key={p.id}>
                        <Rect
                          x={p.x - p.w / 2}
                          y={p.y - p.h / 2}
                          width={p.w}
                          height={p.h}
                          rx={8}
                          fill={topic ? colors.primary : '#FFFFFF'}
                          stroke={topic ? colors.primary : '#9AA8C7'}
                          strokeWidth={1.5}
                        />
                        {p.lines.map((l, j) => (
                          <SvgText
                            key={j}
                            x={p.x}
                            y={p.y - p.h / 2 + 6 + FONT + j * (FONT + 3) - 2}
                            fontSize={FONT}
                            fontWeight={topic ? 'bold' : 'normal'}
                            fill={topic ? '#FFFFFF' : colors.text}
                            textAnchor="middle"
                          >
                            {l}
                          </SvgText>
                        ))}
                      </G>
                    );
                  })}
                </Svg>
              </ScrollView>

              <Card>
                <Text style={styles.h2}>Bağlantılar</Text>
                {map.edges.length === 0 && <Text style={styles.muted}>Bağlantı bulunamadı.</Text>}
                {map.edges.map((e, i) => (
                  <Text key={i} style={styles.body}>
                    <Text style={{ fontWeight: '600' }}>{byId[e.source]?.label}</Text>
                    <Text style={{ color: colors.muted }}> → {e.label} → </Text>
                    <Text style={{ fontWeight: '600' }}>{byId[e.target]?.label}</Text>
                  </Text>
                ))}
              </Card>
              <Button title="Haritayı yeniden oluştur" kind="secondary" onPress={generate} busy={busy} />
            </>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}
