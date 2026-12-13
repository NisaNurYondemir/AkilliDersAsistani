import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { API_URL } from '../lib/api';
import { useSession } from '../lib/session';
import { colors } from '../lib/theme';

export default function Giris() {
  const router = useRouter();
  const { signIn } = useSession();
  const [mode, setMode] = useState<'giris' | 'kayit'>('giris');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setMessage(null);
    try {
      await signIn(email.trim(), password, mode);
      router.replace('/derslerim');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Bir hata oluştu.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={styles.page}>
      <View style={styles.card}>
        <Text style={styles.title}>Akıllı Ders Asistanı</Text>
        <Text style={styles.subtitle}>
          {mode === 'giris' ? 'Hesabınıza giriş yapın' : 'Yeni hesap oluşturun'}
        </Text>
        <TextInput
          style={styles.input}
          placeholder="E-posta"
          autoCapitalize="none"
          keyboardType="email-address"
          value={email}
          onChangeText={setEmail}
        />
        <TextInput
          style={styles.input}
          placeholder="Şifre (en az 6 karakter)"
          secureTextEntry
          value={password}
          onChangeText={setPassword}
        />
        {message && <Text style={styles.error}>{message}</Text>}
        <Pressable
          style={[styles.button, busy && { opacity: 0.6 }]}
          disabled={busy || !email || password.length < 6}
          onPress={submit}
        >
          <Text style={styles.buttonText}>{mode === 'giris' ? 'Giriş yap' : 'Kayıt ol'}</Text>
        </Pressable>
        <Pressable onPress={() => setMode(mode === 'giris' ? 'kayit' : 'giris')}>
          <Text style={styles.link}>
            {mode === 'giris' ? 'Hesabınız yok mu? Kayıt olun' : 'Hesabınız var mı? Giriş yapın'}
          </Text>
        </Pressable>
      </View>
      <Text style={styles.footer}>Sunucu: {API_URL}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: colors.bg, justifyContent: 'center', padding: 16 },
  card: {
    backgroundColor: colors.card,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 24,
    gap: 12,
    width: '100%',
    maxWidth: 420,
    alignSelf: 'center',
  },
  title: { fontSize: 24, fontWeight: '700', color: colors.text },
  subtitle: { fontSize: 15, color: colors.muted, marginBottom: 8 },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    padding: 12,
    fontSize: 16,
    color: colors.text,
  },
  button: { backgroundColor: colors.primary, borderRadius: 8, padding: 14, alignItems: 'center' },
  buttonText: { color: '#fff', fontWeight: '600', fontSize: 16 },
  link: { color: colors.primary, textAlign: 'center', marginTop: 4 },
  error: { color: colors.danger },
  footer: { color: colors.muted, fontSize: 12, textAlign: 'center', marginTop: 16 },
});
