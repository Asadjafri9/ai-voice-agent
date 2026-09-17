"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { ErrorState, ListSkeleton, PageHeader, StatusBadge } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { formatAddress, formatDateTime, titleCase } from "@/lib/format";
import type { Appointment, Customer } from "@/types";

type Detail = { appointment: Appointment; customer: Customer | null };
const ACTIONS: { status: Appointment["status"]; label: string; variant: "outline" | "destructive" }[] = [
  { status: "completed", label: "Mark completed", variant: "outline" },
  { status: "no_show", label: "Mark no-show", variant: "outline" },
  { status: "cancelled", label: "Cancel appointment", variant: "destructive" },
];

export default function AppointmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { toast } = useToast();
  const [updating, setUpdating] = useState(false);

  const fetcher = useCallback(() => api.get<Detail>(`/appointments/${id}`), [id]);
  const { data, loading, error, lastUpdated, refresh } = usePolling(fetcher);

  async function setStatus(status: string) {
    setUpdating(true);
    try {
      await api.patch(`/appointments/${id}/status`, { status });
      toast(`Appointment marked ${titleCase(status).toLowerCase()}.`);
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the appointment.", "error");
    } finally {
      setUpdating(false);
    }
  }

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const { appointment, customer } = data;
  const canAct = appointment.status === "confirmed";

  return (
    <div>
      <Link
        href="/dashboard/appointments"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to appointments
      </Link>

      <PageHeader
        title={titleCase(appointment.service_slug)}
        description={appointment.label ?? formatDateTime(appointment.start_at)}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge status={appointment.status} />
            {canAct &&
              ACTIONS.map((action) => (
                <Button
                  key={action.status}
                  variant={action.variant}
                  disabled={updating}
                  onClick={() => void setStatus(action.status)}
                >
                  {action.label}
                </Button>
              ))}
          </div>
        }
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Visit details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <dt className="text-muted-foreground">Starts</dt>
              <dd>{formatDateTime(appointment.start_at)}</dd>
              <dt className="text-muted-foreground">Ends</dt>
              <dd>{formatDateTime(appointment.end_at)}</dd>
              <dt className="text-muted-foreground">Service</dt>
              <dd>{titleCase(appointment.service_slug)}</dd>
              <dt className="text-muted-foreground">Booked via</dt>
              <dd>{titleCase(appointment.source)}</dd>
              <dt className="text-muted-foreground">Created</dt>
              <dd>{formatDateTime(appointment.created_at)}</dd>
              <dt className="text-muted-foreground">Last updated</dt>
              <dd>{lastUpdated?.toLocaleTimeString() ?? "—"}</dd>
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
                <dd>{customer.phone}</dd>
                <dt className="text-muted-foreground">Address</dt>
                <dd>{formatAddress(customer.address)}</dd>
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
      </div>
    </div>
  );
}
