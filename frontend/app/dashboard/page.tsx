"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { ArrowRight, CircleAlert } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ConfirmDialog } from "@/components/dialog";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { setCached } from "@/lib/cache";
import {
  formatDuration,
  formatLocalDate,
  formatPercent,
  formatPhone,
  formatTimeInZone,
  outcomeLabel,
  relativeTime,
  tzName,
} from "@/lib/format";
import type { Appointment, Overview } from "@/types";

const KPI_HELP: Record<string, string> = {
  calls: "Calls that connected to the receptionist today.",
  booked: "Appointments created today, whatever their current status.",
  rate: "Share of completed calls that produced an appointment.",
  completed: "Visits marked complete today.",
};

function KpiCard({
  href,
  label,
  value,
  sub,
  help,
}: {
  href: string;
  label: string;
  value: string;
  sub?: string;
  help: string;
}) {
  return (
    <Link
      href={href}
      className="group rounded-xl border bg-card p-5 shadow-card transition-shadow hover:shadow-lift focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>}
      <p className="mt-2 text-xs text-muted-foreground/80">{help}</p>
    </Link>
  );
}

function StatusBar({
  label,
  count,
  total,
  href,
  barClass,
}: {
  label: string;
  count: number;
  total: number;
  href: string;
  barClass: string;
}) {
  const pct = total > 0 ? Math.max((count / total) * 100, count > 0 ? 4 : 0) : 0;
  return (
    <Link
      href={href}
      className="group block rounded-lg px-2 py-1.5 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="tabular-nums text-muted-foreground">{count}</span>
      </div>
      <div className="mt-1 h-2 overflow-hidden rounded-full bg-muted" aria-hidden>
        <div className={`h-full rounded-full ${barClass}`} style={{ width: `${pct}%` }} />
      </div>
    </Link>
  );
}

export default function OverviewPage() {
  const { toast } = useToast();
  const fetcher = useCallback(async () => {
    const data = await api.get<Overview>("/dashboard/overview?trend_days=7");
    setCached("tz", data.meta.timezone);
    return data;
  }, []);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 5000, "overview");
  const [pendingAction, setPendingAction] = useState<{ appointment: Appointment; status: string } | null>(null);
  const [acting, setActing] = useState(false);

  async function transition(appointment: Appointment, status: string) {
    setActing(true);
    try {
      await api.patch(`/appointments/${appointment.id}/status`, { status });
      toast("Appointment updated.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the appointment.", "error");
    } finally {
      setActing(false);
      setPendingAction(null);
    }
  }

  if (loading && !data) return <ListSkeleton rows={8} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const tz = data.meta.timezone;
  const zoneName = tzName(tz) || tz;
  const today = data.today;
  const totalCalls = data.trend.reduce((sum, day) => sum + day.calls_answered, 0);
  const totalBooked = data.trend.reduce((sum, day) => sum + day.appointments_booked, 0);
  const statusTotal = Object.values(data.appointment_status).reduce((a, b) => a + b, 0);
  const schedule = data.schedule.today.length ? data.schedule.today : data.schedule.next;

  return (
    <div>
      <PageHeader
        title="Overview"
        description={`The latest activity from your AI receptionist · Today, ${formatLocalDate(data.meta.local_date)} · ${zoneName}`}
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />}
      />

      {data.attention.length > 0 && (
        <div className="mb-4 space-y-2" role="region" aria-label="Needs attention">
          {data.attention.map((item) => (
            <Link
              key={item.type}
              href={item.href}
              className="flex items-center gap-3 rounded-xl border border-amber-300/60 bg-amber-50 px-4 py-3 text-sm text-amber-900 shadow-card transition-colors hover:bg-amber-100/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <CircleAlert className="h-4 w-4 shrink-0" aria-hidden />
              <span className="flex-1 font-medium">{item.message}</span>
              <ArrowRight className="h-4 w-4 shrink-0" aria-hidden />
            </Link>
          ))}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard href="/dashboard/calls" label="Calls answered today" value={String(today.calls_answered)} help={KPI_HELP.calls} />
        <KpiCard
          href="/dashboard/appointments?tab=all"
          label="Appointments booked today"
          value={String(today.appointments_booked)}
          help={KPI_HELP.booked}
        />
        <KpiCard
          href="/dashboard/calls"
          label="Booking rate today"
          value={formatPercent(today.booking_rate)}
          sub={`${today.booking_numerator} of ${today.booking_denominator} completed calls booked`}
          help={KPI_HELP.rate}
        />
        <KpiCard
          href="/dashboard/appointments?tab=past&status=completed"
          label="Visits completed today"
          value={String(today.visits_completed)}
          help={KPI_HELP.completed}
        />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Calls and bookings</CardTitle>
            <p className="text-sm text-muted-foreground">Daily totals in {zoneName} · Last 7 days</p>
          </CardHeader>
          <CardContent>
            <p className="mb-3 text-sm text-muted-foreground">
              {totalCalls} call{totalCalls === 1 ? "" : "s"} produced {totalBooked} appointment
              {totalBooked === 1 ? "" : "s"} in the last 7 days.
            </p>
            <div className="h-52" role="img" aria-label="Grouped bar chart of answered calls and booked appointments per day">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.trend} margin={{ left: -20, right: 8, top: 4 }} barGap={2}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="weekday"
                    tickLine={false}
                    axisLine={false}
                    fontSize={12}
                    tickFormatter={(_, index) =>
                      index === 0 || index === data.trend.length - 1
                        ? formatLocalDate(data.trend[index].date)
                        : data.trend[index].weekday
                    }
                  />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} />
                  <Tooltip
                    cursor={{ fill: "hsl(var(--muted))" }}
                    labelFormatter={(_, payload) =>
                      payload?.[0]?.payload?.date ? formatLocalDate(payload[0].payload.date) : ""
                    }
                    formatter={(value, name) => [
                      value,
                      name === "calls_answered" ? "Calls answered" : "Appointments booked",
                    ]}
                  />
                  <Bar dataKey="calls_answered" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="appointments_booked" fill="hsl(174 62% 35%)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-2 flex items-center gap-4 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-primary" aria-hidden /> Calls answered
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm" style={{ background: "hsl(174 62% 35%)" }} aria-hidden /> Appointments
                booked
              </span>
            </div>
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer text-muted-foreground hover:text-foreground">View data</summary>
              <table className="mt-2 w-full text-left text-xs">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-1 font-medium">Date</th>
                    <th className="py-1 font-medium">Calls answered</th>
                    <th className="py-1 font-medium">Appointments booked</th>
                    <th className="py-1 font-medium">Booking rate</th>
                  </tr>
                </thead>
                <tbody>
                  {data.trend.map((day) => (
                    <tr key={day.date} className="border-b last:border-0">
                      <td className="py-1.5">{formatLocalDate(day.date)}</td>
                      <td className="py-1.5 tabular-nums">{day.calls_answered}</td>
                      <td className="py-1.5 tabular-nums">{day.appointments_booked}</td>
                      <td className="py-1.5 tabular-nums">{formatPercent(day.booking_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Appointment status</CardTitle>
            <p className="text-sm text-muted-foreground">Visits scheduled in the next 7 days</p>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <StatusBar
              label="Confirmed"
              count={data.appointment_status.confirmed}
              total={statusTotal}
              href="/dashboard/appointments?tab=upcoming"
              barClass="bg-emerald-500"
            />
            <StatusBar
              label="Completed"
              count={data.appointment_status.completed}
              total={statusTotal}
              href="/dashboard/appointments?tab=all&status=completed"
              barClass="bg-sky-500"
            />
            <StatusBar
              label="Cancelled"
              count={data.appointment_status.cancelled}
              total={statusTotal}
              href="/dashboard/appointments?tab=cancelled"
              barClass="bg-muted-foreground/50"
            />
            <StatusBar
              label="No-show"
              count={data.appointment_status.no_show}
              total={statusTotal}
              href="/dashboard/appointments?tab=all&status=no_show"
              barClass="bg-amber-500"
            />
            {statusTotal === 0 && (
              <p className="px-2 pt-2 text-sm text-muted-foreground">No visits scheduled in the next 7 days.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>{data.schedule.today.length ? "Today's schedule" : "Next appointments"}</CardTitle>
            <Link
              href="/dashboard/appointments?tab=today"
              className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
            >
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </CardHeader>
          <CardContent>
            {schedule.length ? (
              <ul className="divide-y">
                {schedule.map((appointment) => (
                  <li key={appointment.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium tabular-nums">
                          {formatTimeInZone(appointment.start_at, tz)} – {formatTimeInZone(appointment.end_at, tz)}
                        </span>
                        <StatusBadge status={appointment.status} />
                      </div>
                      <p className="mt-0.5 truncate">
                        <Link
                          href={`/dashboard/appointments/${appointment.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {appointment.customer_name ?? formatPhone(appointment.customer_phone)}
                        </Link>
                        <span className="text-muted-foreground"> · {formatPhone(appointment.customer_phone)}</span>
                      </p>
                      <p className="truncate text-muted-foreground">
                        {appointment.service_name ?? appointment.service_slug}
                        {appointment.issue ? ` — ${appointment.issue}` : ""}
                      </p>
                    </div>
                    {appointment.status === "confirmed" && (
                      <div className="flex shrink-0 flex-col items-end gap-1 sm:flex-row">
                        <Button
                          variant="ghost"
                          className="h-7 px-2 text-xs"
                          onClick={() => void transition(appointment, "completed")}
                          disabled={acting}
                        >
                          Complete
                        </Button>
                        <Button
                          variant="ghost"
                          className="h-7 px-2 text-xs"
                          onClick={() => void transition(appointment, "no_show")}
                          disabled={acting}
                        >
                          No-show
                        </Button>
                        <Button
                          variant="ghost"
                          className="h-7 px-2 text-xs text-destructive hover:text-destructive"
                          onClick={() => setPendingAction({ appointment, status: "cancelled" })}
                          disabled={acting}
                        >
                          Cancel
                        </Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="Nothing scheduled"
                hint="When callers book visits they appear here."
                action={
                  <Link href="/dashboard/availability">
                    <Button variant="outline" className="mt-2">
                      Review availability
                    </Button>
                  </Link>
                }
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Recent calls</CardTitle>
            <Link href="/dashboard/calls" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </CardHeader>
          <CardContent>
            {data.recent_calls.length ? (
              <ul className="divide-y">
                {data.recent_calls.map((call) => (
                  <li key={call.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                    <div className="min-w-0">
                      <Link href={`/dashboard/calls/${call.id}`} className="font-medium text-primary hover:underline">
                        {call.caller_name ?? formatPhone(call.caller_phone)}
                      </Link>
                      <p className="truncate text-muted-foreground">
                        {call.processing ? (
                          <span className="font-medium text-amber-700">Processing…</span>
                        ) : (
                          outcomeLabel(call.outcome)
                        )}
                        {call.appointment_id && (
                          <>
                            {" · "}
                            <Link href={`/dashboard/appointments/${call.appointment_id}`} className="text-primary hover:underline">
                              Appointment booked
                            </Link>
                          </>
                        )}
                      </p>
                    </div>
                    <div className="shrink-0 text-right text-xs text-muted-foreground">
                      <p title={call.at}>{relativeTime(call.at)}</p>
                      <p className="tabular-nums">{formatDuration(call.duration_seconds)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No calls yet" hint="Calls handled by the receptionist will appear here." />
            )}
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={pendingAction !== null}
        onClose={() => setPendingAction(null)}
        onConfirm={() => pendingAction && void transition(pendingAction.appointment, pendingAction.status)}
        title="Cancel this appointment?"
        confirmLabel="Cancel appointment"
        destructive
        busy={acting}
        message={
          pendingAction && (
            <>
              This cancels the {formatTimeInZone(pendingAction.appointment.start_at, tz)} visit for{" "}
              {pendingAction.appointment.customer_name ?? "this customer"}. The time slot becomes available to callers
              again.
            </>
          )
        }
      />
    </div>
  );
}
