import { Nunito_500Medium } from '@expo-google-fonts/nunito/500Medium';
import { Nunito_700Bold } from '@expo-google-fonts/nunito/700Bold';
import { Nunito_800ExtraBold } from '@expo-google-fonts/nunito/800ExtraBold';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { Platform } from 'react-native';

import { SessionProvider } from '../lib/session';
import { colors } from '../lib/theme';

export default function RootLayout() {
  const [loaded, error] = useFonts({ Nunito_500Medium, Nunito_700Bold, Nunito_800ExtraBold });
  // Telefonda "Ana Ekrana Ekle" ile uygulama gibi açılsın (iPhone'da bildirimler için gerekir).
  useEffect(() => {
    if (Platform.OS !== 'web' || document.querySelector('link[rel="manifest"]')) return;
    document.head.append(
      Object.assign(document.createElement('link'), { rel: 'manifest', href: '/manifest.json' }),
      Object.assign(document.createElement('link'), { rel: 'apple-touch-icon', href: '/icon.png' }),
    );
  }, []);
  if (!loaded && !error) return null;
  return (
    <SessionProvider>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }} />
    </SessionProvider>
  );
}
