import { Redirect, Stack, useRouter } from 'expo-router';
import { useEffect } from 'react';
import { Platform } from 'react-native';

import { useSession } from '../../lib/session';

export default function AppLayout() {
  const { session, loading } = useSession();
  const router = useRouter();

  // Tekrar hatırlatmasına dokunulunca ilgili dersin kartlarını aç.
  useEffect(() => {
    if (Platform.OS === 'web') return;
    let sub: { remove: () => void } | undefined;
    import('expo-notifications').then((N) => {
      sub = N.addNotificationResponseReceivedListener((r) => {
        const courseId = r.notification.request.content.data?.courseId;
        if (typeof courseId === 'string') router.push({ pathname: '/ders/[id]/kartlar', params: { id: courseId } });
      });
    });
    return () => sub?.remove();
  }, [router]);

  if (!loading && !session) return <Redirect href="/giris" />;
  return <Stack screenOptions={{ headerShown: false }} />;
}
