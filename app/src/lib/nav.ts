import { useRouter } from 'expo-router';

/** Geri dönülecek ekran yoksa (bağlantıyla doğrudan açılmışsa) dersin sayfasına gider. */
export function useBack(courseId?: string) {
  const router = useRouter();
  return () => {
    if (router.canGoBack()) router.back();
    else if (courseId) router.replace({ pathname: '/ders/[id]', params: { id: courseId } });
    else router.replace('/derslerim');
  };
}

export const message = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);
