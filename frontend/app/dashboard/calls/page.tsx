"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { PhoneCall } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, OutcomeBadge, PageHeader, PollStatus } from "@/components/states";
import { Button, Card, CardContent, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatDateTime, formatDuration, titleCase } from "@/lib/format";
import type { Call } from "@/types";

const OUTCOMES = [
  "appointment_booked",
  "information_only",
  "unsupported_service_area",
  "no_available_slot",
  "caller_disconnected",
  "booking_failed",
  "safety_redirect",
];

type CallsResponse = { calls: Call[]; next_cursor: string | null };

export default function CallsPage() {
  const [outcome, setOutcome] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Call[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);

  const fetcher = useCallback(async () => {
    const params = new URLSearchParams({ limit: "25" });
    if (outcome) params.set("outcome", outcome);
    const data = await api.get<CallsResponse>(`/calls?${params}`);
    setCursor(data.next_cursor);
    setOlder([]);
    return data.calls;
  }, [outcome]);

  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher);

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams({ limit: "25", cursor });
      if (outcome) params.set("outcome", outcome);
      const data = await api.get<CallsResponse>(`/calls?${params}`);
      setOlder((current) => [...current, ...data.calls]);
      setCursor(data.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  const calls = [...(data ?? []), ...older];

  return (
    <div>
      <PageHeader
        title="Calls"
        description="Every inbound call handled by the AI receptionist."
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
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
          <option value="">All</option>
          {OUTCOMES.map((value) => (
            <option key={value} value={value}>
              {titleCase(value)}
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
                    <TableHead>Intent</TableHead>
                    <TableHead>Outcome</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {calls.map((call) => (
                    <TableRow key={call.id}>
                      <TableCell>
                        <Link href={`/dashboard/calls/${call.id}`} className="font-medium text-primary hover:underline">
                          {call.caller_phone ?? "Unknown caller"}
                        </Link>
                      </TableCell>
                      <TableCell>{formatDateTime(call.started_at)}</TableCell>
                      <TableCell>{formatDuration(call.duration_seconds)}</TableCell>
                      <TableCell>{titleCase(call.intent)}</TableCell>
                      <TableCell>
                        <OutcomeBadge outcome={call.outcome} />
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
