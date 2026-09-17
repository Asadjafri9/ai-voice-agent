"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { ConfirmDialog } from "@/components/dialog";
import { ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { formatAddress, formatDateTimeInZone, formatPhone, titleCase, tzName } from "@/lib/format";
import type { Appointment, Customer } from "@/types";

type Detail = {
  appointment: Appointment;
  customer: Customer | null;
  call: { id: string; outcome?: string } | null;
  timezone: string;
};

export default function AppointmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { toast } = useToast();
  const [updating, setUpdating] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);

  const fetcher = useCallback(() => api.get<Detail>(`/appointments/${id}`), [id]);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 5000, `appt:${id}`);

  async function setStatus(status: string) {
    setUpdating(true);
    try {
      await api.patch(`/appointments/${id}/status`, { status });
      toast("Appointment updated.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the appointment.", "error");
    } finally {
      setUpdating(false);
      setConfirmCancel(false);
    }
  }

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const { appointment, customer, call } = data;
  const tz = data.timezone;
  const canAct = appointment.status === "confirmed";
  const canUndo = appointment.status === "completed" || appointment.status === "no_show";

  return (
    <div>
      <Link
        href="/dashboard/appointments"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to appointments
      </Link>

      <PageHeader
        title={appointment.service_name ?? titleCase(appointment.service_slug)}
        description={`${appointment.label ?? formatDateTimeInZone(appointment.start_at, tz)} · ${tzName(tz)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
            <StatusBadge status={appointment.status} />
            {canAct && (
              <>
                <Button variant="outline" disabled={updating} onClick={() => void setStatus("completed")}>
                  Mark complete
                </Button>
                <Button variant="outline" disabled={updating} onClick={() => void setStatus("no_show")}>
                  Mark no-show
                </Button>
                <Button variant="destructive" disabled={updating} onClick={() => setConfirmCancel(true)}>
                  Cancel appointment
                </Button>
              </>
            )}
            {canUndo && (
              <Button variant="outline" disabled={updating} onClick={() => void setStatus("confirmed")}>
                Undo — back to confirmed
              </Button>
            )}
          </div>
        }
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Schedule and service</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <dt className="text-muted-foreground">Starts</dt>
              <dd>{formatDateTimeInZone(appointment.start_at, tz)}</dd>
              <dt className="text-muted-foreground">Ends</dt>
              <dd>{formatDateTimeInZone(appointment.end_at, tz)}</dd>
              <dt className="text-muted-foreground">Service</dt>
              <dd>{appointment.service_name ?? titleCase(appointment.service_slug)}</dd>
              <dt className="text-muted-foreground">Booked by</dt>
              <dd>{appointment.source_label ?? titleCase(appointment.source)}</dd>
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Customer</CardTitle>
          </CardHeader>
          <CardContent>
            {customer ? (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Name</dt>
                <dd>{customer.name}</dd>
                <dt className="text-muted-foreground">Phone</dt>
                <dd>
                  <a href={`tel:${customer.phone}`} className="text-primary hover:underline">
                    {formatPhone(customer.phone)}
                  </a>
                </dd>
                <dt className="text-muted-foreground">Service address</dt>
                <dd>{formatAddress(appointment.service_address ?? customer.address)}</dd>
              </dl>
            ) : (
              <p className="text-sm text-muted-foreground">Customer details unavailable.</p>
            )}
            {customer && (
              <Link
                href={`/dashboard/customers/${customer.id}`}
                className="mt-3 inline-block text-sm font-medium text-primary hover:underline"
              >
                View customer record
              </Link>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Issue</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm leading-relaxed">{appointment.issue || "No issue description was captured."}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Source and history</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <dt className="text-muted-foreground">Booked by</dt>
              <dd>{appointment.source_label ?? titleCase(appointment.source)}</dd>
              <dt className="text-muted-foreground">Booked at</dt>
              <dd>{formatDateTimeInZone(appointment.created_at, tz)}</dd>
            </dl>
            {call && (
              <Link
                href={`/dashboard/calls/${call.id}`}
                className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
              >
                View the call that booked this <ArrowRight className="h-3.5 w-3.5" aria-hidden />
              </Link>
            )}
            {appointment.status_history && appointment.status_history.length > 0 && (
              <ol className="mt-4 space-y-1.5 border-t pt-3 text-sm">
                {appointment.status_history.map((entry, index) => (
                  <li key={index} className="flex items-center justify-between gap-3">
                    <span>
                      {titleCase(entry.status)}
                      {entry.actor ? <span className="text-muted-foreground"> · {titleCase(entry.actor)}</span> : null}
                    </span>
                    <time className="text-xs text-muted-foreground">{formatDateTimeInZone(entry.at, tz)}</time>
                  </li>
                ))}
              </ol>
            )}
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() => void setStatus("cancelled")}
        title="Cancel this appointment?"
        confirmLabel="Cancel appointment"
        destructive
        busy={updating}
        message={
          <>
            This cancels the visit for {customer?.name ?? "this customer"}. The time slot becomes available to callers
            again.
          </>
        }
      />
    </div>
  );
}
