"use client";

import Link from "next/link";
import { useCallback } from "react";
import { ArrowRight, CalendarCheck, PhoneCall, TrendingUp, UserPlus } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatDateTime, formatPercent } from "@/lib/format";
import type { ActivityItem, Call, Summary } from "@/types";

type OverviewData = { summary: Summary; activity: ActivityItem[]; calls: Call[] };

const trendDays = Array.from({ length: 7 }, (_, index) => {
  const day = new Date();
  day.setDate(day.getDate() - (6 - index));
  return day;
});

function callTrend(calls: Call[]) {
  return trendDays.map((day) => {
    const key = day.toDateString();
    const count = calls.filter((call) => call.started_at && new Date(call.started_at).toDateString() === key).length;
    return { day: day.toLocaleDateString(undefined, { weekday: "short" }), calls: count };
  });
}

const metrics = [
  { key: "calls", label: "Calls today", icon: PhoneCall, tile: "bg-sky-100 text-sky-600", select: (s: Summary) => s.calls_today },
  { key: "booked", label: "Appointments booked", icon: CalendarCheck, tile: "bg-emerald-100 text-emerald-600", select: (s: Summary) => s.appointments_booked_today },
  { key: "customers", label: "New customers", icon: UserPlus, tile: "bg-violet-100 text-violet-600", select: (s: Summary) => s.new_customers_today },
  { key: "rate", label: "Booking rate", icon: TrendingUp, tile: "bg-amber-100 text-amber-600", select: (s: Summary) => formatPercent(s.booking_rate) },
] as const;

export default function OverviewPage() {
  const fetcher = useCallback(async (): Promise<OverviewData> => {
    const [summary, activity, calls] = await Promise.all([
      api.get<Summary>("/dashboard/summary"),
      api.get<{ activity: ActivityItem[] }>("/dashboard/activity?limit=8"),
      api.get<{ calls: Call[] }>("/calls?limit=100"),
    ]);
    return { summary, activity: activity.activity, calls: calls.calls };
  }, []);

  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher);

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;

  const summary = data?.summary;

  return (
    <div>
      <PageHeader
        title="Overview"
        description={summary ? `Today in ${summary.timezone}` : undefined}
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => (
          <Card key={metric.key} className="transition-shadow hover:shadow-lift">
            <CardContent className="flex items-center gap-4 p-5">
              <div className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${metric.tile}`}>
                <metric.icon className="h-5 w-5" aria-hidden />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm text-muted-foreground">{metric.label}</p>
                <p className="mt-0.5 text-2xl font-semibold tabular-nums tracking-tight">
                  {summary ? metric.select(summary) : "—"}
                </p>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Calls this week</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-52" role="img" aria-label="Bar chart of calls per day over the last seven days">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={callTrend(data?.calls ?? [])} margin={{ left: -20, right: 8, top: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="day" tickLine={false} axisLine={false} fontSize={12} />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} />
                  <Tooltip cursor={{ fill: "hsl(var(--muted))" }} />
                  <Bar dataKey="calls" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Upcoming appointments</CardTitle>
            <Link href="/dashboard/appointments" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </CardHeader>
          <CardContent>
            {summary?.upcoming_appointments.length ? (
              <ul className="divide-y">
                {summary.upcoming_appointments.map((appointment) => (
                  <li key={appointment.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <Link href={`/dashboard/appointments/${appointment.id}`} className="font-medium text-primary hover:underline">
                      {appointment.label ?? formatDateTime(appointment.start_at)}
                    </Link>
                    <StatusBadge status={appointment.status} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-sm text-muted-foreground">No upcoming appointments yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Recent activity</CardTitle>
        </CardHeader>
        <CardContent>
          {data?.activity.length ? (
            <ul className="divide-y">
              {data.activity.map((item) => (
                <li key={`${item.type}-${item.id}`} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <div className="min-w-0">
                    <Link
                      href={item.type === "call" ? `/dashboard/calls/${item.id}` : `/dashboard/appointments/${item.id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {item.label}
                    </Link>
                    <p className="truncate text-muted-foreground">{item.detail}</p>
                  </div>
                  <time className="shrink-0 text-xs text-muted-foreground">{formatDateTime(item.at)}</time>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Activity will appear here as calls come in.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
