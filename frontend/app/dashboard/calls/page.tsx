"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useMemo, useRef, useState } from "react";
import { PhoneCall } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, OutcomeBadge, PageHeader, PollStatus } from "@/components/states";
import { Button, Card, CardContent, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { getCached, setCached } from "@/lib/cache";
import { formatDateTimeInZone, formatDuration, formatPhone } from "@/lib/format";
import type { Call, CallsResponse } from "@/types";

const OUTCOME_FILTERS = [
  { value: "", label: "All outcomes" },
  { value: "appointment_booked", label: "Appointment booked" },
  { value: "information_only", label: "Information only" },
  { value: "booking_failed", label: "Could not book" },
  { value: "caller_disconnected", label: "Disconnected" },
  { value: "safety_redirect", label: "Safety redirect" },
  { value: "unknown", label: "No outcome yet" },
  { value: "processing", label: "Still processing" },
];

function StateTag({ call }: { call: Call }) {
  if (call.state === "in_call") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-amber-700" role="status">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-500" aria-hidden />
        in call
      </span>
    );
  }
  if (call.state === "finishing") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-amber-700" role="status">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-500" aria-hidden />
        finishing details
      </span>
    );
  }
  if (call.state === "needs_review") {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-800" role="status">
        needs review
      </span>
    );
  }
  return null;
}

function OutcomeCell({ call }: { call: Call }) {
  const known = call.outcome && call.outcome !== "unknown";
  if (call.state === "ready" && known) {
    return <OutcomeBadge outcome={call.outcome} />;
  }
  if (known) {
    return (
      <span className="inline-flex items-center gap-1.5">
        <OutcomeBadge outcome={call.outcome} />
        <StateTag call={call} />
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <StateTag call={call} />
      {!call.state || call.state === "ready" ? <OutcomeBadge outcome={call.outcome} /> : null}
    </span>
  );
}

function CallsPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const outcome = searchParams.get("outcome") ?? "";
  const from = searchParams.get("from") ?? "";
  const to = searchParams.get("to") ?? "";

  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Call[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [tz, setTz] = useState(() => getCached<string>("tz") ?? "UTC");

  const queryString = useMemo(() => {
    const params = new URLSearchParams({ limit: "25" });
    if (outcome) params.set("outcome", outcome);
    if (from) params.set("from", from);
    if (to) params.set("to", to);
    return params.toString();
  }, [outcome, from, to]);

  const setParams = useCallback(
    (patch: Record<string, string>) => {
      const next = new URLSearchParams(searchParams.toString());
      for (const [key, value] of Object.entries(patch)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      const qs = next.toString();
      router.replace(`/dashboard/calls${qs ? `?${qs}` : ""}`);
    },
    [searchParams, router],
  );

  // Polls must not wipe paginated rows — reset them only when the query changes.
  const lastQuery = useRef<string | null>(null);
  const fetcher = useCallback(async () => {
    const data = await api.get<CallsResponse>(`/calls?${queryString}`);
    if (lastQuery.current !== queryString) {
      lastQuery.current = queryString;
      setOlder([]);
    }
    setCursor(data.next_cursor);
    if (data.timezone) {
      setTz(data.timezone);
      setCached("tz", data.timezone);
    }
    return data.calls;
  }, [queryString]);

  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(
    fetcher,
    15000,
    `calls:${queryString}`,
  );

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const data = await api.get<CallsResponse>(`/calls?${queryString}&cursor=${encodeURIComponent(cursor)}`);
      setOlder((current) => [...current, ...data.calls]);
      setCursor(data.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  const seen = new Set<string>();
  const calls = [...(data ?? []), ...older].filter((c) => (seen.has(c.id) ? false : (seen.add(c.id), true)));

  return (
    <div>
      <PageHeader
        title="Calls"
        description="Call history, outcomes, summaries, and transcripts."
        actions={
          <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex items-center gap-2">
          <label htmlFor="outcome-filter" className="text-sm font-medium">
            Outcome
          </label>
          <select
            id="outcome-filter"
            value={outcome}
            onChange={(event) => setParams({ outcome: event.target.value })}
            className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          >
            {OUTCOME_FILTERS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="calls-from" className="text-sm font-medium">
            From
          </label>
          <input
            id="calls-from"
            type="date"
            value={from}
            onChange={(event) => setParams({ from: event.target.value })}
            className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          />
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="calls-to" className="text-sm font-medium">
            To
          </label>
          <input
            id="calls-to"
            type="date"
            value={to}
            onChange={(event) => setParams({ to: event.target.value })}
            className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          />
        </div>
        {(from || to) && (
          <Button variant="ghost" className="h-9 px-2 text-sm" onClick={() => setParams({ from: "", to: "" })}>
            Clear dates
          </Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          {loading && !data ? (
            <ListSkeleton />
          ) : error && !data ? (
            <ErrorState message={error} onRetry={refresh} />
          ) : calls.length === 0 ? (
            <EmptyState
              icon={<PhoneCall className="h-8 w-8" aria-hidden />}
              title="No calls found"
              hint={
                outcome || from || to
                  ? "No calls match these filters — try widening the range."
                  : "Inbound calls answered by the receptionist will appear here automatically."
              }
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Caller</TableHead>
                    <TableHead>Started</TableHead>
                    <TableHead>Duration</TableHead>
                    <TableHead>Outcome</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {calls.map((call) => (
                    <TableRow key={call.id}>
                      <TableCell>
                        <Link href={`/dashboard/calls/${call.id}`} className="font-medium text-primary hover:underline">
                          {call.caller_phone ? formatPhone(call.caller_phone) : (call.caller_label ?? "Unknown caller")}
                        </Link>
                        {call.summary && (
                          <p className="mt-0.5 max-w-xs truncate text-xs text-muted-foreground" title={call.summary}>
                            {call.summary}
                          </p>
                        )}
                      </TableCell>
                      <TableCell>{formatDateTimeInZone(call.started_at ?? call.created_at, tz)}</TableCell>
                      <TableCell>{formatDuration(call.duration_seconds)}</TableCell>
                      <TableCell>
                        <OutcomeCell call={call} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {cursor && (
                <div className="border-t p-3 text-center">
                  <Button variant="outline" onClick={loadMore} disabled={loadingMore}>
                    {loadingMore ? "Loading…" : "Load more"}
                  </Button>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function CallsPage() {
  return (
    <Suspense fallback={<ListSkeleton rows={8} />}>
      <CallsPageInner />
    </Suspense>
  );
}
