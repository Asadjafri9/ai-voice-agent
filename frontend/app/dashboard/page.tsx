"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback } from "react";
import { ArrowRight, CircleAlert } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { setCached } from "@/lib/cache";
import { cn } from "@/lib/utils";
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
import type { Overview, OverviewMetrics } from "@/types";

const PERIODS = [
  { value: "today", label: "Today" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
] as const;

type Period = (typeof PERIODS)[number]["value"];

const PERIOD_PHRASE: Record<Period, string> = {
  today: "today",
  "7d": "in the last 7 days",
  "30d": "in the last 30 days",
};

const METRIC_HELP: Record<string, string> = {
  calls: "Calls that connected to the receptionist in this period.",
  booked: "Appointments created in this period, whatever their current status.",
  rate: "Share of completed calls that produced an appointment.",
};

function plural(count: number, singular: string, pluralForm?: string) {
  return `${count} ${count === 1 ? singular : (pluralForm ?? `${singular}s`)}`;
}

function ValueSentence({ metrics, period }: { metrics: OverviewMetrics; period: Period }) {
  const phrase = PERIOD_PHRASE[period];
  if (metrics.calls_answered === 0 && metrics.appointments_booked === 0) {
    return (
      <p className="text-lg text-muted-foreground">
        No calls or bookings {phrase} yet. When your receptionist handles calls, results appear here.
      </p>
    );
  }
  const rate = metrics.booking_denominator > 0 ? ` — a ${formatPercent(metrics.booking_rate)} call-to-booking rate` : "";
  return (
    <p className="text-lg leading-relaxed">
      Your AI receptionist handled <strong className="font-semibold">{plural(metrics.calls_answered, "call")}</strong>{" "}
      and booked <strong className="font-semibold">{plural(metrics.appointments_booked, "appointment")}</strong> {phrase}
      {rate}.
    </p>
  );
}

function MetricCard({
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

function TrendChart({ trend, zoneName }: { trend: Overview["trend"]; zoneName: string }) {
  const max = Math.max(1, ...trend.map((d) => d.calls_answered));
  return (
    <div className="mt-4">
      <div className="flex items-end gap-2" role="img" aria-label="Daily calls and bookings bar chart">
        {trend.map((day) => (
          <div key={day.date} className="flex min-w-0 flex-1 flex-col items-center gap-1">
            <div className="flex h-28 w-full items-end justify-center gap-1">
              <div
                className="w-3 rounded-t bg-primary"
                style={{ height: `${(day.calls_answered / max) * 100}%` }}
                title={`${formatLocalDate(day.date)}: ${day.calls_answered} calls`}
              />
              <div
                className="w-3 rounded-t"
                style={{
                  height: `${(day.appointments_booked / max) * 100}%`,
                  background: "hsl(174 62% 35%)",
                }}
                title={`${formatLocalDate(day.date)}: ${day.appointments_booked} booked`}
              />
            </div>
            <span className="truncate text-[11px] text-muted-foreground">{day.weekday}</span>
          </div>
        ))}
      </div>
      <div className="mt-2 flex items-center gap-4 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-primary" aria-hidden /> Calls answered
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: "hsl(174 62% 35%)" }} aria-hidden /> Appointments
          booked
        </span>
        <span className="ml-auto">{zoneName}</span>
      </div>
      <table className="mt-3 w-full text-left text-xs">
        <thead>
          <tr className="border-b text-muted-foreground">
            <th className="py-1 font-medium">Date</th>
            <th className="py-1 font-medium">Calls answered</th>
            <th className="py-1 font-medium">Appointments booked</th>
            <th className="py-1 font-medium">Booking rate</th>
          </tr>
        </thead>
        <tbody>
          {trend.map((day) => (
            <tr key={day.date} className="border-b last:border-0">
              <td className="py-1.5">{formatLocalDate(day.date)}</td>
              <td className="py-1.5 tabular-nums">{day.calls_answered}</td>
              <td className="py-1.5 tabular-nums">{day.appointments_booked}</td>
              <td className="py-1.5 tabular-nums">{formatPercent(day.booking_rate)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OverviewPageInner() {
  const router = useRouter();
  const params = useSearchParams();
  const period = (params.get("period") as Period) || "7d";

  const fetcher = useCallback(async () => {
    const data = await api.get<Overview>(`/dashboard/overview?trend_days=7&period=${period}`);
    setCached("tz", data.meta.timezone);
    return data;
  }, [period]);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(
    fetcher,
    15000,
    `overview:${period}`,
  );

  if (loading && !data) return <ListSkeleton rows={8} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const tz = data.meta.timezone;
  const zoneName = tzName(tz) || tz;
  const metrics = data.metrics;
  const schedule = data.schedule.today.length ? data.schedule.today : data.schedule.next;
  const periodFrom = data.meta.period_from;
  const periodTo = data.meta.period_to;
  const callsHref = `/dashboard/calls?from=${periodFrom}&to=${periodTo}`;
  const bookedHref = `/dashboard/appointments?tab=all&created_from=${periodFrom}&created_to=${periodTo}`;
  const bookedCallsHref = `/dashboard/calls?outcome=appointment_booked&from=${periodFrom}&to=${periodTo}`;

  return (
    <div>
      <PageHeader
        title="Overview"
        description={`The latest activity from your AI receptionist · Today, ${formatLocalDate(data.meta.local_date)} · ${zoneName}`}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-lg border bg-card p-0.5" role="group" aria-label="Time period">
              {PERIODS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={period === option.value}
                  onClick={() => router.replace(`/dashboard?period=${option.value}`)}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                    period === option.value
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
          </div>
        }
      />

      <ValueSentence metrics={metrics} period={period} />

      {data.attention.length > 0 && (
        <div className="mt-4 space-y-2" role="region" aria-label="Needs attention">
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

      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        <MetricCard
          href={callsHref}
          label={`Calls answered ${PERIOD_PHRASE[period]}`}
          value={String(metrics.calls_answered)}
          sub={`${metrics.calls_completed} completed`}
          help={METRIC_HELP.calls}
        />
        <MetricCard
          href={bookedHref}
          label={`Appointments booked ${PERIOD_PHRASE[period]}`}
          value={String(metrics.appointments_booked)}
          help={METRIC_HELP.booked}
        />
        <MetricCard
          href={bookedCallsHref}
          label={`Call-to-booking rate ${PERIOD_PHRASE[period]}`}
          value={formatPercent(metrics.booking_rate)}
          sub={`${metrics.booking_numerator} of ${metrics.booking_denominator} completed calls booked`}
          help={METRIC_HELP.rate}
        />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>{data.schedule.today.length ? "Today's schedule" : "Next appointments"}</CardTitle>
            <Link
              href="/dashboard/appointments?tab=upcoming"
              className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
            >
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </CardHeader>
          <CardContent>
            {schedule.length ? (
              <ul className="divide-y">
                {schedule.map((appointment) => (
                  <li key={appointment.id} className="py-3 text-sm">
                    <Link
                      href={`/dashboard/appointments/${appointment.id}`}
                      className="block rounded-lg px-1 py-1 -mx-1 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <div className="flex items-center gap-2">
                        <span className="font-medium tabular-nums">
                          {formatTimeInZone(appointment.start_at, tz)} – {formatTimeInZone(appointment.end_at, tz)}
                        </span>
                        <StatusBadge status={appointment.status} />
                      </div>
                      <p className="mt-0.5 truncate font-medium">
                        {appointment.customer_name ?? formatPhone(appointment.customer_phone)}
                        <span className="font-normal text-muted-foreground">
                          {" "}
                          · {formatPhone(appointment.customer_phone)}
                        </span>
                      </p>
                      <p className="truncate text-muted-foreground">
                        {appointment.service_name ?? appointment.service_slug}
                        {appointment.issue ? ` — ${appointment.issue}` : ""}
                      </p>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="Nothing scheduled"
                hint="When callers book visits they appear here."
                action={
                  <Link href="/dashboard/availability" className="mt-2 inline-block text-sm text-primary hover:underline">
                    Review availability
                  </Link>
                }
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Latest call outcomes</CardTitle>
            <Link href={callsHref} className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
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

      <details className="group mt-4">
        <summary className="cursor-pointer list-none rounded-xl border bg-card px-5 py-3 text-sm font-medium text-muted-foreground shadow-card transition-colors hover:text-foreground [&::-webkit-details-marker]:hidden">
          Show 7-day trend
          <span className="float-right text-xs group-open:rotate-90 transition-transform">▸</span>
        </summary>
        <Card className="mt-2">
          <CardContent className="pt-4">
            <TrendChart trend={data.trend} zoneName={zoneName} />
          </CardContent>
        </Card>
      </details>
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense fallback={<ListSkeleton rows={8} />}>
      <OverviewPageInner />
    </Suspense>
  );
}
