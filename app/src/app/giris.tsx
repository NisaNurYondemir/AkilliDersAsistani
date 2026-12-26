import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, TextInput, View, useWindowDimensions } from 'react-native';

import { Icon, type IconName } from '../components/icon';
import { Button, Card, ErrorNote, Page, T, styles } from '../components/ui';
import { useSession } from '../lib/session';
import { type Tint, colors, tints } from '../lib/theme';

const FEATURES: { icon: IconName; tint: Tint; text: string }[] = [
  { icon: 'chat', tint: 'mor', text: 'Notlarına soru sor, cevabın sayfasını gör' },
  { icon: 'quiz', tint: 'pembe', text: 'Ezberi değil kavrayışı ölçen testler çöz' },
  { icon: 'calendar', tint: 'yesil', text: 'Günlerini kendin ayarladığın bir plan kur' },
];

export default function Giris() {
  const router = useRouter();
  const { signIn, signInAsGuest } = useSession();
  const wide = useWindowDimensions().width >= 860;
  const [mode, setMode] = useState<'giris' | 'kayit'>('giris');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState<'misafir' | 'hesap' | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: 'misafir' | 'hesap', fn: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    try {
      await fn();
      router.replace('/derslerim');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Bir hata oluştu.');
    } finally {
      setBusy(null);
    }
  }

  const ready = !!email.trim() && password.length >= 6;
  const submit = () => ready && run('hesap', () => signIn(email.trim(), password, mode));

  return (
    <Page maxWidth={960}>
      <View style={{ flexDirection: wide ? 'row' : 'column', gap: wide ? 48 : 24, alignItems: wide ? 'center' : 'stretch', paddingTop: wide ? 90 : 16 }}>
        <View style={{ flex: wide ? 1 : undefined, gap: 16 }}>
          <T s={wide ? 38 : 30} w="b" style={{ lineHeight: wide ? 46 : 37 }}>
            Akıllı Ders Asistanı
          </T>
          <T s={17} c={colors.muted}>
            Ders slaytını ya da notunu yükle, sınava onunla hazırlan.
          </T>
          <View style={{ gap: 10 }}>
            {FEATURES.map((f) => (
              <View key={f.icon} style={styles.row}>
                <View style={{ width: 38, height: 38, borderRadius: 12, backgroundColor: tints[f.tint].bg, alignItems: 'center', justifyContent: 'center' }}>
                  <Icon name={f.icon} color={tints[f.tint].ink} />
                </View>
                <T style={{ flex: 1 }}>{f.text}</T>
              </View>
            ))}
          </View>
        </View>

        <Card style={{ width: wide ? 380 : '100%', padding: 22, gap: 12 }}>
          <Button title="Kayıt olmadan dene" icon="spark" onPress={() => run('misafir', signInAsGuest)} busy={busy === 'misafir'} disabled={busy === 'hesap'} />
          <T s={13} c={colors.muted} style={{ textAlign: 'center' }}>
            Misafir hesabı 7 gün sonra içindekilerle birlikte silinir.
          </T>
          <View style={{ height: 1, backgroundColor: colors.border, marginVertical: 4 }} />
          <T w="m">{mode === 'giris' ? 'Hesabına giriş yap' : 'Yeni hesap oluştur'}</T>
          <TextInput
            style={styles.input}
            placeholder="E-posta"
            placeholderTextColor={colors.muted}
            autoCapitalize="none"
            keyboardType="email-address"
            value={email}
            onChangeText={setEmail}
          />
          <TextInput
            style={styles.input}
            placeholder="Şifre (en az 6 karakter)"
            placeholderTextColor={colors.muted}
            secureTextEntry
            value={password}
            onChangeText={setPassword}
            onSubmitEditing={submit}
          />
          <ErrorNote text={error} />
          <Button title={mode === 'giris' ? 'Giriş yap' : 'Kayıt ol'} kind="soft" onPress={submit} busy={busy === 'hesap'} disabled={!ready || busy === 'misafir'} />
          <Pressable accessibilityRole="button" onPress={() => setMode(mode === 'giris' ? 'kayit' : 'giris')}>
            <T s={14} c={colors.primary} style={{ textAlign: 'center' }}>
              {mode === 'giris' ? 'Hesabın yok mu? Kayıt ol' : 'Hesabın var mı? Giriş yap'}
            </T>
          </Pressable>
        </Card>
      </View>
      <T s={13} c={colors.muted} style={{ textAlign: 'center', marginTop: 20 }}>
        Yüklediğin belgeler yapay zeka için Google Gemini'ye gönderilir. Kişisel ya da gizli bilgi içeren belge yükleme.
      </T>
    </Page>
  );
}
