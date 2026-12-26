import { type Href, Redirect, Stack, useRouter } from 'expo-router';
import { useEffect } from 'react';
import { Platform } from 'react-native';

import { JobToast } from '../../components/jobs';
import { JobsProvider } from '../../lib/jobs';
import { useSession } from '../../lib/session';

export default function AppLayout() {
  const { session, loading } = useSession();
  const router = useRouter();

  // Bildirime dokununca ilgili çalışmayı aç (web'de bunu sw.js yapar).
  useEffect(() => {
    if (Platform.OS === 'web') return;
    let sub: { remove: () => void } | undefined;
    import('expo-notifications').then((N) => {
      sub = N.addNotificationResponseReceivedListener((r) => {
        const url = r.notification.request.content.data?.url;
        if (typeof url === 'string') router.push(url as Href);
      });
    });
    return () => sub?.remove();
  }, [router]);

  if (!loading && !session) return <Redirect href="/giris" />;
  return (
    <JobsProvider>
      <Stack screenOptions={{ headerShown: false }} />
      <JobToast />
    </JobsProvider>
  );
}
