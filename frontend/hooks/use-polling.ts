"use client";

import { useCallback, useEffect, useRef, useState } from "react";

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
 */
export function usePolling<T>(fetcher: () => Promise<T>, intervalMs = 5000): PollingState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [degraded, setDegraded] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const failures = useRef(0);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const result = await fetcherRef.current();
      failures.current = 0;
      setDegraded(false);
      setData(result);
      setError(null);
      setLastUpdated(new Date());
    } catch (err) {
      failures.current += 1;
      if (failures.current >= 2) setDegraded(true);
      setError(err instanceof Error ? err.message : "Unable to load data.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | null = null;

    const start = () => {
      void refresh();
      timer = setInterval(() => void refresh(), intervalMs);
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
