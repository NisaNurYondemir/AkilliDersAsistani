import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, type ScrollViewInstance, Text, TextInput, View } from 'react-native';

import { Button, Screen, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { colors } from '../../../../lib/theme';
import type { Answer, Source } from '../../../../lib/types';

type Turn = { id: number; question: string; answer?: Answer; error?: string };

export default function SoruSor() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const scroll = useRef<ScrollViewInstance>(null);

  async function send() {
    const q = question.trim();
    if (q.length < 2 || busy) return;
    const turn: Turn = { id: Date.now(), question: q };
    setTurns((t) => [...t, turn]);
    setQuestion('');
    setBusy(true);
    try {
      const answer = await api.ask(id, q);
      setTurns((t) => t.map((x) => (x.id === turn.id ? { ...x, answer } : x)));
    } catch (e) {
      const error = e instanceof Error ? e.message : 'Cevap alınamadı.';
      setTurns((t) => t.map((x) => (x.id === turn.id ? { ...x, error } : x)));
    } finally {
      setBusy(false);
      setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 50);
    }
  }

  function openSource(s: Source) {
    router.push({ pathname: '/kaynak/[docId]', params: { docId: s.document_id, page: String(s.page), quote: s.quote } });
  }

  return (
    <Screen>
      <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace({ pathname: '/ders/[id]', params: { id } }))}>
        <Text style={{ color: colors.primary, fontSize: 15 }}>‹ Ders paneli</Text>
      </Pressable>
      <Text style={styles.h1}>Soru sor</Text>
      <Text style={styles.muted}>Cevaplar yalnızca bu dersin dosyalarından yazılır. Kaynak etiketine dokununca ilgili sayfa açılır.</Text>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView ref={scroll} contentContainerStyle={{ gap: 12, paddingVertical: 8 }}>
          {turns.length === 0 && (
            <Text style={[styles.muted, { marginTop: 16 }]}>Örnek: "A* algoritması hangi değeri en küçük yapan düğümü seçer?"</Text>
          )}
          {turns.map((t) => (
            <View key={t.id} style={{ gap: 8 }}>
              <View style={{ alignSelf: 'flex-end', backgroundColor: colors.primary, borderRadius: 12, padding: 12, maxWidth: '85%' }}>
                <Text style={{ color: '#fff', fontSize: 15 }}>{t.question}</Text>
              </View>
              <View style={{ alignSelf: 'flex-start', backgroundColor: colors.card, borderColor: colors.border, borderWidth: 1, borderRadius: 12, padding: 12, maxWidth: '92%', gap: 10 }}>
                {!t.answer && !t.error && <ActivityIndicator />}
                {t.error && <Text style={styles.error}>{t.error}</Text>}
                {t.answer && !t.answer.found && (
                  <Text style={styles.body}>Bu dersin dosyalarında bu sorunun cevabını bulamadım. Soruyu farklı kelimelerle sormayı ya da ilgili dosyayı yüklemeyi deneyebilirsin.</Text>
                )}
                {t.answer?.parts.map((p, i) => (
                  <View key={i} style={{ gap: 6 }}>
                    <Text style={styles.body}>{p.text}</Text>
                    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                      {p.sources.map((s, j) => (
                        <Pressable
                          key={j}
                          onPress={() => openSource(s)}
                          style={{ borderRadius: 999, borderWidth: 1, borderColor: colors.primary, paddingVertical: 4, paddingHorizontal: 10 }}
                        >
                          <Text style={{ color: colors.primary, fontSize: 13 }}>
                            {s.file_name}, s. {s.page}
                          </Text>
                        </Pressable>
                      ))}
                    </View>
                  </View>
                ))}
              </View>
            </View>
          ))}
        </ScrollView>

        <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-end', paddingTop: 8 }}>
          <TextInput
            style={[styles.input, { flex: 1, maxHeight: 120 }]}
            placeholder="Sorunu yaz"
            value={question}
            onChangeText={setQuestion}
            multiline
            onSubmitEditing={send}
            blurOnSubmit
            returnKeyType="send"
          />
          <View style={{ width: 96 }}>
            <Button title="Sor" onPress={send} busy={busy} disabled={question.trim().length < 2} />
          </View>
        </View>
      </KeyboardAvoidingView>
    </Screen>
  );
}
