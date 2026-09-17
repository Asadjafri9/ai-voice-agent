"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback } from "react";
import { ArrowLeft } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatAddress, formatDateTime, titleCase } from "@/lib/format";
import type { Appointment, Customer } from "@/types";

type Detail = { customer: Customer; appointments: Appointment[] };

export default function CustomerDetailPage() {
  const { id } = useParams<{ id: string }>();

  const fetcher = useCallback(() => api.get<Detail>(`/customers/${id}`), [id]);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 5000, `customer:${id}`);

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const { customer, appointments } = data;

  return (
    <div>
      <Link
        href="/dashboard/customers"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to customers
      </Link>

      <PageHeader
        title={customer.name || "Customer"}
        description={customer.phone}
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />}
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Contact</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <dt className="text-muted-foreground">Name</dt>
              <dd>{customer.name || "—"}</dd>
              <dt className="text-muted-foreground">Phone</dt>
              <dd>{customer.phone}</dd>
              <dt className="text-muted-foreground">Address</dt>
              <dd>{formatAddress(customer.address)}</dd>
              <dt className="text-muted-foreground">Customer since</dt>
              <dd>{formatDateTime(customer.created_at)}</dd>
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Appointment history</CardTitle>
          </CardHeader>
          <CardContent>
            {appointments.length ? (
              <ul className="divide-y">
                {appointments.map((appointment) => (
                  <li key={appointment.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <Link
                      href={`/dashboard/appointments/${appointment.id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      {appointment.label ?? formatDateTime(appointment.start_at)}
                    </Link>
                    <span className="text-muted-foreground">{titleCase(appointment.service_slug)}</span>
                    <StatusBadge status={appointment.status} />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No appointments" hint="This customer has no visits on record." />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
