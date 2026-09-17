"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { CalendarCheck } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { Button, Card, CardContent, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatDateTime, titleCase } from "@/lib/format";
import type { Appointment } from "@/types";

type AppointmentsResponse = { appointments: Appointment[]; next_cursor: string | null };

export default function AppointmentsPage() {
  const [status, setStatus] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Appointment[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);

  const fetcher = useCallback(async () => {
    const params = new URLSearchParams({ limit: "25" });
    if (status) params.set("status", status);
    const data = await api.get<AppointmentsResponse>(`/appointments?${params}`);
    setCursor(data.next_cursor);
    setOlder([]);
    return data.appointments;
  }, [status]);

  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher);

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams({ limit: "25", cursor });
      if (status) params.set("status", status);
      const data = await api.get<AppointmentsResponse>(`/appointments?${params}`);
      setOlder((current) => [...current, ...data.appointments]);
      setCursor(data.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  const appointments = [...(data ?? []), ...older];

  return (
    <div>
      <PageHeader
        title="Appointments"
        description="Booked service visits, updated live as calls complete."
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
      />

      <div className="mb-4 flex items-center gap-2">
        <label htmlFor="status-filter" className="text-sm font-medium">
          Status
        </label>
        <select
          id="status-filter"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="h-9 rounded-md border border-input bg-card px-3 text-sm"
        >
          <option value="">All</option>
          {["confirmed", "completed", "cancelled", "no_show"].map((value) => (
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
          ) : appointments.length === 0 ? (
            <EmptyState
              icon={<CalendarCheck className="h-8 w-8" aria-hidden />}
              title="No appointments yet"
              hint="When a caller books a visit, it will appear here within seconds."
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Scheduled</TableHead>
                    <TableHead>Service</TableHead>
                    <TableHead>Source</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {appointments.map((appointment) => (
                    <TableRow key={appointment.id}>
                      <TableCell>
                        <Link
                          href={`/dashboard/appointments/${appointment.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {appointment.label ?? formatDateTime(appointment.start_at)}
                        </Link>
                      </TableCell>
                      <TableCell>{titleCase(appointment.service_slug)}</TableCell>
                      <TableCell>{titleCase(appointment.source)}</TableCell>
                      <TableCell>
                        <StatusBadge status={appointment.status} />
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
