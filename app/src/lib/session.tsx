import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';

import { api, setToken, setUnauthorizedHandler } from './api';
import { loadSession, saveSession, type StoredSession } from './storage';

type SessionState = {
  session: StoredSession | null;
  loading: boolean;
  signIn: (email: string, password: string, mode: 'giris' | 'kayit') => Promise<void>;
  signInAsGuest: () => Promise<void>;
  isGuest: boolean;
  signOut: () => void;
};

const SessionContext = createContext<SessionState>({
  session: null,
  loading: true,
  signIn: async () => {},
  signInAsGuest: async () => {},
  isGuest: false,
  signOut: () => {},
});

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<StoredSession | null>(null);
  const [loading, setLoading] = useState(true);

  const apply = useCallback((s: StoredSession | null) => {
    setToken(s?.token ?? null);
    setSession(s);
    saveSession(s);
  }, []);

  useEffect(() => {
    loadSession().then((s) => {
      setToken(s?.token ?? null);
      setSession(s);
      setLoading(false);
    });
    setUnauthorizedHandler(() => apply(null));
  }, [apply]);

  const signIn = useCallback(
    async (email: string, password: string, mode: 'giris' | 'kayit') => {
      const s = mode === 'giris' ? await api.login(email, password) : await api.register(email, password);
      apply(s);
    },
    [apply],
  );

  const signInAsGuest = useCallback(async () => apply(await api.guest()), [apply]);

  const signOut = useCallback(() => apply(null), [apply]);

  const isGuest = !!session?.user.email.endsWith('@misafir.local');

  return (
    <SessionContext.Provider value={{ session, loading, signIn, signInAsGuest, isGuest, signOut }}>{children}</SessionContext.Provider>
  );
}

export const useSession = () => useContext(SessionContext);
