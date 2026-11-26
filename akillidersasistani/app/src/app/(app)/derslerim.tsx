import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useSession } from '../../lib/session';
import { supabase } from '../../lib/supabase';
import { colors } from '../../lib/theme';

// Derslerim ekranı. Ders listesi ve "yeni ders" 2. günde eklenecek.
export default function Derslerim() {
  const { session } = useSession();
  return (
    <View style={styles.page}>
      <View style={styles.header}>
        <Text style={styles.title}>Derslerim</Text>
        <Pressable onPress={() => supabase.auth.signOut()}>
          <Text style={styles.link}>Çıkış</Text>
        </Pressable>
      </View>
      <Text style={styles.muted}>{session?.user.email}</Text>
      <View style={styles.empty}>
        <Text style={styles.muted}>Henüz ders yok. İlk dersini ekleyip PDF yükleyebileceksin.</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: colors.bg, padding: 16, paddingTop: 48, gap: 8 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  title: { fontSize: 26, fontWeight: '700', color: colors.text },
  link: { color: colors.primary, fontSize: 15 },
  muted: { color: colors.muted, fontSize: 15 },
  empty: {
    marginTop: 24,
    padding: 24,
    borderRadius: 12,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.border,
    alignItems: 'center',
  },
});
