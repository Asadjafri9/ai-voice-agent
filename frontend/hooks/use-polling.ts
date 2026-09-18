"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getCached, getCachedAt, setCached } from "@/lib/cache";

export type PollingState<T> = {
  data: T | null;
  loading: boolean;
  error: string | null;
  lastUpdated: Date | null;
  degraded: boolean;
  refreshing: boolean;
  refresh: () => Promise<void>;
};

/**
 * Polls `fetcher` every `intervalMs` while the tab is visible.
 * `degraded` becomes true after two consecutive failures and clears on success.
 * When `cacheKey` is given, the last successful result seeds the initial render
 * (stale-while-revalidate) so revisiting a page is instant.
 */
export function usePolling<T>(fetcher: () => Promise<T>, intervalMs = 5000, cacheKey?: string): PollingState<T> {
  const [data, setData] = useState<T | null>(() => (cacheKey ? getCached<T>(cacheKey) : null));
  const [loading, setLoading] = useState(() => !(cacheKey && getCached(cacheKey)));
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(() => (cacheKey ? getCachedAt(cacheKey) : null));
  const [degraded, setDegraded] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const failures = useRef(0);
  const inFlight = useRef(false);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;
  const cacheKeyRef = useRef(cacheKey);
  cacheKeyRef.current = cacheKey;

  const refresh = useCallback(async () => {
    // Skip this tick if the previous request is still running — a slow backend
    // must never cause overlapping polls.
    if (inFlight.current) return;
    inFlight.current = true;
    setRefreshing(true);
    try {
      const result = await fetcherRef.current();
      failures.current = 0;
      setDegraded(false);
      setData(result);
      setError(null);
      setLastUpdated(new Date());
      if (cacheKeyRef.current) setCached(cacheKeyRef.current, result);
    } catch (err) {
      failures.current += 1;
      if (failures.current >= 2) setDegraded(true);
      setError(err instanceof Error ? err.message : "Unable to load data.");
    } finally {
      inFlight.current = false;
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  // When the key changes (e.g. filter/tab change), seed from its cache entry,
  // then revalidate — a key change is an "entry" and must fetch even when the
  // interval is disabled, otherwise the loading state never resolves.
  useEffect(() => {
    if (!cacheKey) return;
    const cached = getCached<T>(cacheKey);
    setData(cached);
    setLoading(!cached);
    setLastUpdated(getCachedAt(cacheKey));
    void refresh();
  }, [cacheKey, refresh]);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | null = null;

    const start = () => {
      void refresh();
      // intervalMs <= 0 → no interval: fetch on entry, on mutations (manual
      // refresh), and each time the tab becomes visible.
      if (intervalMs > 0) timer = setInterval(() => void refresh(), intervalMs);
    };
    const stop = () => {
      if (timer) clearInterval(timer);
      timer = null;
    };
    const onVisibility = () => (document.hidden ? stop() : start());

    start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [intervalMs, refresh]);

  return { data, loading, error, lastUpdated, degraded, refreshing, refresh };
}
