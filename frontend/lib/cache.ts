// Tiny in-memory stale-while-revalidate cache for dashboard polling pages.
// Pages seed their initial render from the cache (instant navigation), then
// the poll refreshes in the background. The sidebar also warms these keys on
// link hover so first visits are fast too.

const store = new Map<string, { data: unknown; at: number }>();
const inflight = new Map<string, Promise<unknown>>();

export function getCached<T>(key: string): T | null {
  const entry = store.get(key);
  return entry ? (entry.data as T) : null;
}

export function getCachedAt(key: string): Date | null {
  const entry = store.get(key);
  return entry ? new Date(entry.at) : null;
}

export function setCached<T>(key: string, data: T): void {
  store.set(key, { data, at: Date.now() });
}

/** Fire-and-forget prefetch; dedupes concurrent requests for the same key. */
export function prefetch<T>(key: string, fetcher: () => Promise<T>): void {
  if (inflight.has(key)) return;
  const pending = fetcher()
    .then((data) => setCached(key, data))
    .catch(() => {
      // Prefetch failures are silent — the page surfaces its own error state.
    })
    .finally(() => inflight.delete(key));
  inflight.set(key, pending);
}
