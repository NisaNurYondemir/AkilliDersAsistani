import { Redirect, Stack } from 'expo-router';

import { useSession } from '../../lib/session';

export default function AppLayout() {
  const { session, loading } = useSession();
  if (!loading && !session) return <Redirect href="/giris" />;
  return <Stack screenOptions={{ headerShown: false }} />;
}
