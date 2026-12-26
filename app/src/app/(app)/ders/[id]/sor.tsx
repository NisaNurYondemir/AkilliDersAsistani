import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, type ScrollViewInstance, TextInput, View } from 'react-native';

import { Icon } from '../../../../components/icon';
import { Button, ErrorNote, Focus, T, Tag, styles } from '../../../../components/ui';
import { api } from '../../../../lib/api';
import { message, useBack } from '../../../../lib/nav';
import { colors, tints } from '../../../../lib/theme';
import type { Answer, AnswerPart, Source } from '../../../../lib/types';

type Turn = { id: number; question: string; answer?: Answer; error?: string };

export default function SoruSor() {
  const { id, q: first } = useLocalSearchParams<{ id: string; q?: string }>();
  const router = useRouter();
  const back = useBack(id);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const scroll = useRef<ScrollViewInstance>(null);
  const asked = useRef(false);

  const send = useCallback(
    async (text: string, before: Turn[]) => {
      const q = text.trim();
      if (q.length < 2) return;
      const turn: Turn = { id: Date.now(), question: q };
      setTurns([...before, turn]);
      setQuestion('');
      setBusy(true);
      const history = before
        .filter((t) => t.answer)
        .slice(-3)
        .map((t) => ({ question: t.question, answer: t.answer!.parts.map((p) => p.text).join('\n').slice(0, 6000) }));
      let result: Partial<Turn>;
      try {
        result = { answer: await api.ask(id, q, history) };
      } catch (e) {
        result = { error: message(e, 'Cevap alınamadı.') };
      }
      setTurns([...before, { ...turn, ...result }]);
      setBusy(false);
    },
    [id],
  );

  // Ders sayfasındaki kutudan gelen soru
  useEffect(() => {
    if (first && !asked.current) {
      asked.current = true;
      send(first, []);
    }
  }, [first, send]);

  const openSource = (s: Source) => router.push({ pathname: '/kaynak/[docId]', params: { docId: s.document_id, page: String(s.page), quote: s.quote } });
  const submit = () => !busy && send(question, turns);

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Focus
        title="Sohbet"
        onClose={back}
        scroll={false}
        maxWidth={760}
        footer={
          <View style={{ flexDirection: 'row', alignItems: 'flex-end', backgroundColor: colors.card, borderRadius: 18, borderWidth: 1, borderColor: tints.mor.line, padding: 6, gap: 6 }}>
            <TextInput
              accessibilityLabel="Sorun"
              style={[styles.input, { flex: 1, minWidth: 0, maxHeight: 120, borderWidth: 0, backgroundColor: 'transparent' }]}
              placeholder="Sorunu yaz"
              placeholderTextColor={colors.muted}
              value={question}
              onChangeText={setQuestion}
              onSubmitEditing={submit}
              returnKeyType="send"
              autoFocus={Platform.OS === 'web'}
            />
            <Button title="Sor" icon="send" onPress={submit} disabled={busy || question.trim().length < 2} />
          </View>
        }
      >
        <ScrollView
          ref={scroll}
          style={{ flex: 1 }}
          contentContainerStyle={{ gap: 18, paddingVertical: 16 }}
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: true })}
          keyboardShouldPersistTaps="handled"
        >
          {turns.length === 0 && (
            <View style={{ alignItems: 'center', gap: 8, paddingTop: 48 }}>
              <Icon name="chat" size={36} color={tints.mor.fill} />
              <T c={colors.muted} style={{ textAlign: 'center', maxWidth: 420 }}>
                Önce kaynaklarına bakarım ve sayfasını gösteririm. Kaynakta yoksa genel bilgimle cevaplar, bunu ayrıca belirtirim.
              </T>
            </View>
          )}
          {turns.map((t) => (
            <View key={t.id} style={{ gap: 10 }}>
              <View style={{ alignSelf: 'flex-end', backgroundColor: tints.mor.line, borderRadius: 18, borderBottomRightRadius: 6, paddingVertical: 10, paddingHorizontal: 14, maxWidth: '85%' }}>
                <T>{t.question}</T>
              </View>
              {t.error ? <ErrorNote text={t.error} /> : !t.answer ? <T c={colors.muted}>Düşünüyorum…</T> : <AnswerView answer={t.answer} onSource={openSource} />}
            </View>
          ))}
        </ScrollView>
      </Focus>
    </KeyboardAvoidingView>
  );
}

function AnswerView({ answer, onSource }: { answer: Answer; onSource: (s: Source) => void }) {
  if (!answer.parts.length) return <T c={colors.muted}>Bu soruya cevap üretemedim. Farklı kelimelerle sormayı dener misin?</T>;
  // Art arda gelen aynı türden bölümler tek blokta gösterilir.
  const blocks: AnswerPart[][] = [];
  for (const p of answer.parts) {
    const last = blocks[blocks.length - 1];
    if (last?.[0].origin === p.origin) last.push(p);
    else blocks.push([p]);
  }
  return (
    <View style={{ gap: 10 }}>
      {blocks.map((block, i) => {
        const general = block[0].origin === 'genel';
        return (
          <View key={i} style={[styles.card, { gap: 10 }, general && { backgroundColor: tints.yesil.bg, borderColor: tints.yesil.line }]}>
            <View style={{ flexDirection: 'row' }}>
              <Tag tint={general ? 'yesil' : 'mavi'} label={general ? 'Genel bilgi, kaynağında yok' : 'Kaynağından'} />
            </View>
            {block.map((p, j) => (
              <View key={j} style={{ gap: 6 }}>
                <T style={{ lineHeight: 24 }}>{p.text}</T>
                <View style={styles.wrap}>
                  {p.sources.map((s, k) => (
                    <Pressable
                      key={k}
                      accessibilityRole="link"
                      onPress={() => onSource(s)}
                      style={{ flexDirection: 'row', alignItems: 'center', gap: 5, borderRadius: 999, backgroundColor: tints.mavi.bg, paddingVertical: 4, paddingHorizontal: 10, maxWidth: '100%' }}
                    >
                      <Icon name="file" size={13} color={tints.mavi.ink} />
                      <T s={13} c={tints.mavi.ink} numberOfLines={1} style={{ flexShrink: 1 }}>
                        {s.file_name}
                      </T>
                      <T s={13} w="m" c={tints.mavi.ink}>
                        s. {s.page}
                      </T>
                    </Pressable>
                  ))}
                </View>
              </View>
            ))}
          </View>
        );
      })}
    </View>
  );
}
