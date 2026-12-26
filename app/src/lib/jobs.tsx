/** Arka planda hazırlanan işler: öğrenci beklemeden başka bir şeyle çalışır, hazır olunca haber verilir. */
import { type Href, useIsFocused } from 'expo-router';
import { type ReactNode, createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';

import { api } from './api';
import { message } from './nav';
import { useSession } from './session';
import type { Job, JobKind, JobList } from './types';

const POLL_MS = 3000;

export const jobTitle: Record<JobKind, string> = {
  test: 'Test',
  ozet: 'Konu özeti',
  kart: "Flashcard'lar",
  harita: 'Kavram haritası',
  acik: 'Açık uçlu soru',
  gun: 'Günlük çalışma',
};

/** Hazır işin açılacağı ekran. */
export function jobTarget(job: Job): Href {
  const params = { id: job.course_id };
  switch (job.kind) {
    case 'test':
      return { pathname: '/test/[quizId]', params: { quizId: job.result!.quiz_id! } };
    case 'ozet':
      return { pathname: '/ozet/[docId]', params: { docId: job.result!.summary_id! } };
    case 'kart':
      return { pathname: '/ders/[id]/kartlar', params: job.params.topic_ids?.length ? { ...params, topics: job.params.topic_ids.join(',') } : params };
    case 'harita':
      return { pathname: '/ders/[id]/harita', params };
    case 'acik':
      return { pathname: '/ders/[id]/acik', params };
    case 'gun':
      return { pathname: '/ders/[id]/bugun', params: { ...params, day: job.params.day_id! } };
  }
}

type JobsState = {
  jobs: Job[];
  usage: JobList['usage'] | null;
  /** Ekranda beklenmeyen, yeni bitmiş iş (kısa bildirim için). */
  fresh: Job | null;
  clearFresh: () => void;
  start: (courseId: string, kind: JobKind, params: object) => Promise<Job>;
  retry: (id: string) => Promise<void>;
  dismiss: (id: string) => void;
  /** Ekran işi kendisi bekliyorsa ayrıca bildirim çıkmaz. Dönen işlev beklemeyi bırakır. */
  watch: (id: string) => () => void;
};

const JobsContext = createContext<JobsState | null>(null);

export function JobsProvider({ children }: { children: ReactNode }) {
  const { session } = useSession();
  const [list, setList] = useState<JobList | null>(null);
  const [fresh, setFresh] = useState<Job | null>(null);
  const running = useRef(new Set<string>());
  const watched = useRef(new Set<string>());
  const token = session?.token;

  const refresh = useCallback(async () => {
    const next = await api.jobs();
    const finished = next.jobs.find((j) => j.status !== 'suruyor' && !j.auto && running.current.has(j.id) && !watched.current.has(j.id));
    running.current = new Set(next.jobs.filter((j) => j.status === 'suruyor').map((j) => j.id));
    if (finished) setFresh(finished);
    setList(next);
  }, []);

  useEffect(() => {
    setList(null);
    setFresh(null);
    running.current.clear();
    if (token) refresh().catch(() => {});
  }, [token, refresh]);

  const busy = !!list?.jobs.some((j) => j.status === 'suruyor');
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => refresh().catch(() => {}), POLL_MS);
    return () => clearInterval(timer);
  }, [busy, refresh]);

  const start = useCallback(
    async (courseId: string, kind: JobKind, params: object) => {
      const job = await api.startJob(courseId, kind, params);
      running.current.add(job.id);
      await refresh().catch(() => {});
      return job;
    },
    [refresh],
  );
  const retry = useCallback(
    async (id: string) => {
      await api.retryJob(id);
      running.current.add(id);
      await refresh();
    },
    [refresh],
  );
  const dismiss = useCallback((id: string) => {
    setFresh((f) => (f?.id === id ? null : f));
    setList((l) => l && { ...l, jobs: l.jobs.filter((j) => j.id !== id) });
    api.dismissJob(id).catch(() => {});
  }, []);
  const watch = useCallback((id: string) => {
    watched.current.add(id);
    return () => {
      watched.current.delete(id);
    };
  }, []);

  return (
    <JobsContext.Provider value={{ jobs: list?.jobs ?? [], usage: list?.usage ?? null, fresh, clearFresh: () => setFresh(null), start, retry, dismiss, watch }}>
      {children}
    </JobsContext.Provider>
  );
}

export const useJobs = () => useContext(JobsContext)!;

/**
 * Bir ekranın kendi işi: başlatır, ekran açıkken bitmesini bekler ve onReady çağırır.
 * Öğrenci ekrandan çıkarsa iş sürer; bitince bildirim ve ders sayfasındaki listeyle haber verilir.
 * Ekrana geri dönülürse süren iş yeniden bulunur.
 */
export function useJob(courseId: string, kind: JobKind, onReady: (job: Job) => void, match: (job: Job) => boolean = () => true) {
  const { jobs, start, dismiss, watch } = useJobs();
  const focused = useIsFocused();
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const waiting = useRef<string | null>(null);
  const job = jobs.find((j) => j.course_id === courseId && j.kind === kind && j.status === 'suruyor' && match(j));
  const id = job?.id;
  if (id) waiting.current = id;

  useEffect(() => (id && focused ? watch(id) : undefined), [id, focused, watch]);

  const done = jobs.find((j) => j.id === waiting.current && j.status !== 'suruyor');
  useEffect(() => {
    if (!done || !focused) return;
    waiting.current = null;
    dismiss(done.id);
    if (done.status === 'hazir') onReady(done);
    else setError(done.error);
    // onReady her çizimde yenilenir; iş bir kez teslim edilir.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [done, focused, dismiss]);

  async function run(params: object) {
    setStarting(true);
    setError(null);
    try {
      const j = await start(courseId, kind, params);
      waiting.current = j.id;
    } catch (e) {
      setError(message(e, 'Hazırlanamadı.'));
    } finally {
      setStarting(false);
    }
  }

  return { run, busy: starting || !!job, error };
}
