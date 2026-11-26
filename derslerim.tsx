import { Link, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, Pressable, Text, TextInput, View } from 'react-native';

import { Button, Card, Screen, styles } from '../../components/ui';
import { useSession } from '../../lib/session';
import { supabase } from '../../lib/supabase';
import { colors } from '../../lib/theme';
import type { Course, ExamType } from '../../lib/types';

export default function Derslerim() {
  const { session } = useSession();
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [examType, setExamType] = useState<ExamType>('universite');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    const { data, error } = await supabase
      .from('courses')
      .select('id, name, exam_type, created_at, documents(count)')
      .order('created_at', { ascending: false });
    setLoading(false);
    if (error) setError(error.message);
    else setCourses(data as Course[]);
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  async function addCourse() {
    if (!session || !name.trim()) return;
    setSaving(true);
    const { error } = await supabase
      .from('courses')
      .insert({ name: name.trim(), exam_type: examType, user_id: session.user.id });
    setSaving(false);
    if (error) {
      setError(error.message);
      return;
    }
    setName('');
    setAdding(false);
    load();
  }

  return (
    <Screen>
      <View style={styles.row}>
        <Text style={styles.h1}>Derslerim</Text>
        <Pressable onPress={() => supabase.auth.signOut()}>
          <Text style={{ color: colors.primary, fontSize: 15 }}>Çıkış</Text>
        </Pressable>
      </View>

      {error && <Text style={styles.error}>{error}</Text>}

      {adding ? (
        <Card>
          <Text style={styles.h2}>Yeni ders</Text>
          <TextInput
            style={styles.input}
            placeholder="Ders adı (ör. Yapay Zeka, YKS Biyoloji)"
            value={name}
            onChangeText={setName}
            autoFocus
          />
          <Text style={styles.muted}>Sınav türü</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {(['universite', 'yks'] as ExamType[]).map((t) => (
              <Pressable
                key={t}
                onPress={() => setExamType(t)}
                style={{
                  flex: 1,
                  padding: 10,
                  borderRadius: 8,
                  borderWidth: 1,
                  borderColor: examType === t ? colors.primary : colors.border,
                  backgroundColor: examType === t ? '#EAF0FE' : colors.card,
                  alignItems: 'center',
                }}
              >
                <Text style={styles.body}>{t === 'universite' ? 'Üniversite (4 şık)' : 'YKS (5 şık)'}</Text>
              </Pressable>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <Button title="Vazgeç" kind="secondary" onPress={() => setAdding(false)} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title="Ekle" onPress={addCourse} disabled={!name.trim()} busy={saving} />
            </View>
          </View>
        </Card>
      ) : (
        <Button title="+ Yeni ders" onPress={() => setAdding(true)} />
      )}

      <FlatList
        data={courses}
        keyExtractor={(c) => c.id}
        contentContainerStyle={{ gap: 8 }}
        ListEmptyComponent={
          loading ? undefined : (
            <Text style={[styles.muted, { textAlign: 'center', marginTop: 24 }]}>
              Henüz ders yok. Bir ders ekleyip PDF veya slayt yükleyerek başla.
            </Text>
          )
        }
        renderItem={({ item }) => {
          const count = item.documents?.[0]?.count ?? 0;
          return (
            <Link href={{ pathname: '/ders/[id]', params: { id: item.id } }} asChild>
              <Pressable>
                <Card>
                  <Text style={styles.h2}>{item.name}</Text>
                  <Text style={styles.muted}>
                    {item.exam_type === 'yks' ? 'YKS' : 'Üniversite'} · {count} dosya
                  </Text>
                </Card>
              </Pressable>
            </Link>
          );
        }}
      />
    </Screen>
  );
}
