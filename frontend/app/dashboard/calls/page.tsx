"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { PhoneCall } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, OutcomeBadge, PageHeader, PollStatus } from "@/components/states";
import { Button, Card, CardContent, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { getCached, setCached } from "@/lib/cache";
import { formatDateTimeInZone, formatDuration, formatPhone } from "@/lib/format";
import type { Call, CallsResponse } from "@/types";

const OUTCOME_FILTERS = [
  { value: "", label: "All" },
  { value: "processing", label: "Processing" },
  { value: "appointment_booked", label: "Appointment booked" },
  { value: "information_only", label: "Information only" },
  { value: "booking_failed", label: "Could not book" },
  { value: "caller_disconnected", label: "Disconnected" },
  { value: "safety_redirect", label: "Safety redirect" },
];

export default function CallsPage() {
  const [outcome, setOutcome] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Call[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [tz, setTz] = useState(() => getCached<string>("tz") ?? "UTC");

  const fetcher = useCallback(async () => {
    const params = new URLSearchParams({ limit: "25" });
    if (outcome && outcome !== "processing") params.set("outcome", outcome);
    const data = await api.get<CallsResponse>(`/calls?${params}`);
    setCursor(data.next_cursor);
    setOlder([]);
    if (data.timezone) {
      setTz(data.timezone);
      setCached("tz", data.timezone);
    }
    return data.calls;
  }, [outcome]);

  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 5000, `calls:${outcome}`);

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams({ limit: "25", cursor });
      if (outcome && outcome !== "processing") params.set("outcome", outcome);
      const data = await api.get<CallsResponse>(`/calls?${params}`);
      setOlder((current) => [...current, ...data.calls]);
      setCursor(data.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  const allCalls = [...(data ?? []), ...older];
  // "Processing" is a client-side filter: calls without a trusted end time.
  const calls = outcome === "processing" ? allCalls.filter((c) => !c.ended_at) : allCalls;

  return (
    <div>
      <PageHeader
        title="Calls"
        description="Call history, outcomes, summaries, and transcripts."
        actions={
          <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
        }
      />

      <div className="mb-4 flex items-center gap-2">
        <label htmlFor="outcome-filter" className="text-sm font-medium">
          Outcome
        </label>
        <select
          id="outcome-filter"
          value={outcome}
          onChange={(event) => setOutcome(event.target.value)}
          className="h-9 rounded-md border border-input bg-card px-3 text-sm"
        >
          {OUTCOME_FILTERS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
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
              title="No calls yet"
              hint="Inbound calls answered by the receptionist will appear here automatically."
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
                          {call.caller_phone ? formatPhone(call.caller_phone) : call.caller_label ?? "Unknown caller"}
                        </Link>
                      </TableCell>
                      <TableCell>{formatDateTimeInZone(call.started_at ?? call.created_at, tz)}</TableCell>
                      <TableCell>{formatDuration(call.duration_seconds)}</TableCell>
                      <TableCell>
                        {call.outcome && call.outcome !== "unknown" ? (
                          <span className="inline-flex items-center gap-1.5">
                            <OutcomeBadge outcome={call.outcome} />
                            {!call.ended_at && (
                              <span
                                className="inline-flex items-center gap-1 text-xs text-amber-700"
                                role="status"
                                title="The call has not fully ended yet — details may still be arriving"
                              >
                                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-500" aria-hidden />
                                in progress
                              </span>
                            )}
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-sm text-amber-700" role="status">
                            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-500" aria-hidden />
                            Processing…
                          </span>
                        )}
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
