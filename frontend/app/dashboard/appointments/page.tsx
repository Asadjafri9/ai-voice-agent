"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CalendarCheck, ChevronDown, Search } from "lucide-react";
import { ConfirmDialog } from "@/components/dialog";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, StatusBadge } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Button, Card, CardContent, Input, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { setCached } from "@/lib/cache";
import {
  APPOINTMENT_STATUS_LABELS,
  formatAddress,
  formatLocalDate,
  formatPhone,
  formatTimeInZone,
  titleCase,
} from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Appointment, AppointmentScope, AppointmentsResponse, Service } from "@/types";

const TABS: { scope: AppointmentScope; label: string }[] = [
  { scope: "today", label: "Today" },
  { scope: "upcoming", label: "Upcoming" },
  { scope: "past", label: "Past" },
  { scope: "cancelled", label: "Cancelled" },
  { scope: "all", label: "All" },
];

const STATUS_OPTIONS: Appointment["status"][] = ["confirmed", "completed", "cancelled", "no_show"];

function RowMenu({
  appointment,
  onAction,
}: {
  appointment: Appointment;
  onAction: (appointment: Appointment, status: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onClick(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const items: { label: string; status: string; destructive?: boolean }[] = [];
  if (appointment.status === "confirmed") {
    items.push(
      { label: "Mark complete", status: "completed" },
      { label: "Mark no-show", status: "no_show" },
      { label: "Cancel appointment", status: "cancelled", destructive: true },
    );
  } else if (appointment.status === "completed" || appointment.status === "no_show") {
    items.push({ label: "Undo — back to confirmed", status: "confirmed" });
  }
  if (items.length === 0) return null;

  return (
    <div ref={ref} className="relative">
      <Button
        variant="outline"
        className="h-8 px-2.5 text-xs"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        Actions <ChevronDown className="h-3.5 w-3.5" aria-hidden />
      </Button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-20 mt-1 w-48 overflow-hidden rounded-lg border bg-card py-1 shadow-lift"
        >
          {items.map((item) => (
            <button
              key={item.status}
              role="menuitem"
              className={cn(
                "block w-full px-3 py-2 text-left text-sm hover:bg-accent",
                item.destructive && "text-destructive",
              )}
              onClick={() => {
                setOpen(false);
                onAction(appointment, item.status);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function AppointmentRow({
  appointment,
  tz,
  selected,
  selectable,
  onSelect,
  onAction,
}: {
  appointment: Appointment;
  tz: string;
  selected: boolean;
  selectable: boolean;
  onSelect: (id: string, checked: boolean) => void;
  onAction: (appointment: Appointment, status: string) => void;
}) {
  return (
    <>
      {/* Desktop row */}
      <TableRow className="hidden md:table-row">
        <TableCell className="w-8">
          <input
            type="checkbox"
            className={cn("h-4 w-4 accent-primary", !selectable && "cursor-not-allowed opacity-25")}
            checked={selected}
            disabled={!selectable}
            title={selectable ? undefined : "Only past confirmed visits can be changed in bulk"}
            onChange={(e) => onSelect(appointment.id, e.target.checked)}
            aria-label={`Select appointment for ${appointment.customer_name ?? "customer"}`}
          />
        </TableCell>
        <TableCell className="whitespace-nowrap tabular-nums">
          {formatTimeInZone(appointment.start_at, tz)} – {formatTimeInZone(appointment.end_at, tz)}
        </TableCell>
        <TableCell>
          <Link href={`/dashboard/appointments/${appointment.id}`} className="font-medium text-primary hover:underline">
            {appointment.customer_name ?? "Customer"}
          </Link>
          <p className="text-xs text-muted-foreground">{formatPhone(appointment.customer_phone)}</p>
        </TableCell>
        <TableCell>{appointment.service_name ?? titleCase(appointment.service_slug)}</TableCell>
        <TableCell className="max-w-56">
          <p className="truncate text-muted-foreground" title={appointment.issue ?? formatAddress(appointment.service_address)}>
            {appointment.issue ?? formatAddress(appointment.service_address)}
          </p>
        </TableCell>
        <TableCell>
          <StatusBadge status={appointment.status} />
        </TableCell>
        <TableCell className="text-xs text-muted-foreground">{appointment.source_label ?? "Manual"}</TableCell>
        <TableCell className="text-right">
          <RowMenu appointment={appointment} onAction={onAction} />
        </TableCell>
      </TableRow>

      {/* Mobile card */}
      <TableRow className="md:hidden">
        <TableCell colSpan={8} className="px-4">
          <div className="rounded-lg border p-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-medium tabular-nums">
                  {formatTimeInZone(appointment.start_at, tz)} – {formatTimeInZone(appointment.end_at, tz)}
                </p>
                <Link
                  href={`/dashboard/appointments/${appointment.id}`}
                  className="font-medium text-primary hover:underline"
                >
                  {appointment.customer_name ?? "Customer"}
                </Link>
                <p className="text-xs text-muted-foreground">{formatPhone(appointment.customer_phone)}</p>
              </div>
              <StatusBadge status={appointment.status} />
            </div>
            <p className="mt-1 text-sm">
              {appointment.service_name ?? titleCase(appointment.service_slug)}
              {appointment.issue ? ` — ${appointment.issue}` : ""}
            </p>
            <div className="mt-2 flex items-center justify-between gap-2">
              {selectable ? (
                <label className="flex items-center gap-2 text-xs text-muted-foreground">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-primary"
                    checked={selected}
                    onChange={(e) => onSelect(appointment.id, e.target.checked)}
                  />
                  Select
                </label>
              ) : (
                <span />
              )}
              <RowMenu appointment={appointment} onAction={onAction} />
            </div>
          </div>
        </TableCell>
      </TableRow>
    </>
  );
}

function AppointmentsPageInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { toast } = useToast();

  const tab = (params.get("tab") as AppointmentScope) || "today";
  const search = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const service = params.get("service") ?? "";
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const createdFrom = params.get("created_from") ?? "";
  const createdTo = params.get("created_to") ?? "";

  const [searchInput, setSearchInput] = useState(search);
  const [cursor, setCursor] = useState<string | null>(null);
  const [older, setOlder] = useState<Appointment[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirm, setConfirm] = useState<
    | { kind: "cancel"; appointment: Appointment }
    | { kind: "bulk"; status: "completed" | "no_show"; ids: string[] }
    | null
  >(null);
  const [busy, setBusy] = useState(false);
  const [services, setServices] = useState<Service[]>([]);

  useEffect(() => {
    api.get<{ services: Service[] }>("/services").then((res) => setServices(res.services)).catch(() => {});
  }, []);

  useEffect(() => setSearchInput(search), [search]);

  const setParams = useCallback(
    (patch: Record<string, string>) => {
      const next = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(patch)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      router.replace(`/dashboard/appointments?${next.toString()}`);
    },
    [params, router],
  );

  const queryString = useMemo(() => {
    const q = new URLSearchParams({ scope: tab, limit: "50" });
    if (search) q.set("search", search);
    if (status) q.set("status", status);
    if (service) q.set("service", service);
    // Bare dates resolve to business-local day bounds on the server.
    if (from) q.set("from", from);
    if (to) q.set("to", to);
    if (createdFrom) q.set("created_from", createdFrom);
    if (createdTo) q.set("created_to", createdTo);
    return q.toString();
  }, [tab, search, status, service, from, to, createdFrom, createdTo]);

  // Polls must not wipe paginated rows or selections — reset them only when
  // the query itself changes.
  const lastQuery = useRef<string | null>(null);
  const fetcher = useCallback(async () => {
    const data = await api.get<AppointmentsResponse>(`/appointments?${queryString}`);
    if (data.timezone) setCached("tz", data.timezone);
    if (lastQuery.current !== queryString) {
      lastQuery.current = queryString;
      setOlder([]);
      setSelected(new Set());
    }
    setCursor(data.next_cursor);
    return data;
  }, [queryString]);

  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 30000, `appts:${queryString}`);
  const tz = data?.timezone ?? "UTC";
  const seen = new Set<string>();
  const appointments = [...(data?.appointments ?? []), ...older].filter((a) =>
    seen.has(a.id) ? false : (seen.add(a.id), true),
  );
  const now = Date.now();

  const groups = useMemo(() => {
    const out: { date: string; items: Appointment[] }[] = [];
    for (const appointment of appointments) {
      const key = appointment.local_date ?? appointment.start_at.slice(0, 10);
      const last = out[out.length - 1];
      if (last && last.date === key) last.items.push(appointment);
      else out.push({ date: key, items: [appointment] });
    }
    return out;
  }, [appointments]);

  const eligibleIds = useMemo(
    () =>
      new Set(
        appointments
          .filter((a) => a.status === "confirmed" && new Date(a.start_at).getTime() < now)
          .map((a) => a.id),
      ),
    [appointments, now],
  );

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const page = await api.get<AppointmentsResponse>(`/appointments?${queryString}&cursor=${encodeURIComponent(cursor)}`);
      setOlder((current) => [...current, ...page.appointments]);
      setCursor(page.next_cursor);
    } finally {
      setLoadingMore(false);
    }
  }

  async function applyStatus(appointment: Appointment, next: string) {
    if (next === "cancelled") {
      setConfirm({ kind: "cancel", appointment });
      return;
    }
    setBusy(true);
    try {
      await api.patch(`/appointments/${appointment.id}/status`, { status: next });
      toast("Appointment updated.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the appointment.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function confirmAction() {
    if (!confirm) return;
    setBusy(true);
    try {
      if (confirm.kind === "cancel") {
        await api.patch(`/appointments/${confirm.appointment.id}/status`, { status: "cancelled" });
        toast("Appointment cancelled — the slot is open for callers again.");
      } else {
        const results = await Promise.allSettled(
          confirm.ids.map((id) => api.patch(`/appointments/${id}/status`, { status: confirm.status })),
        );
        const failed = results.filter((r) => r.status === "rejected").length;
        toast(
          failed
            ? `${confirm.ids.length - failed} updated, ${failed} failed — review the list.`
            : `${confirm.ids.length} appointment${confirm.ids.length === 1 ? "" : "s"} updated.`,
          failed ? "error" : "success",
        );
      }
      setSelected(new Set());
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update.", "error");
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  const activeFilters: { key: string; label: string; clear: () => void }[] = [];
  if (search) activeFilters.push({ key: "q", label: `“${search}”`, clear: () => setParams({ q: "" }) });
  if (status) activeFilters.push({ key: "status", label: APPOINTMENT_STATUS_LABELS[status] ?? status, clear: () => setParams({ status: "" }) });
  if (service)
    activeFilters.push({
      key: "service",
      label: services.find((s) => s.slug === service)?.name ?? titleCase(service),
      clear: () => setParams({ service: "" }),
    });
  if (from || to)
    activeFilters.push({
      key: "range",
      label: `${from || "…"} → ${to || "…"}`,
      clear: () => setParams({ from: "", to: "" }),
    });

  const showStatusFilter = tab === "all" || tab === "past" || tab === "today";
  const showRange = tab === "all" || tab === "past";
  const selectedList = [...selected];

  return (
    <div>
      <PageHeader
        title="Appointments"
        description="Booked service visits, grouped by day in business time."
        actions={
          <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-1 border-b" role="tablist" aria-label="Appointment views">
        {TABS.map((item) => (
          <button
            key={item.scope}
            role="tab"
            aria-selected={tab === item.scope}
            onClick={() => setParams({ tab: item.scope, status: item.scope === "cancelled" ? "" : status })}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-sm font-medium transition-colors",
              tab === item.scope
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {item.label}
            {data && (
              <span className="ml-1.5 rounded-full bg-muted px-1.5 py-0.5 text-xs tabular-nums">
                {data.counts[item.scope] ?? 0}
              </span>
            )}
          </button>
        ))}
      </div>

      <div className="mb-3 flex flex-wrap items-end gap-3">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden />
          <Input
            aria-label="Search customer name or phone"
            placeholder="Search name or phone"
            className="w-56 pl-8"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && setParams({ q: searchInput })}
            onBlur={() => searchInput !== search && setParams({ q: searchInput })}
          />
        </div>
        <select
          aria-label="Filter by service"
          value={service}
          onChange={(e) => setParams({ service: e.target.value })}
          className="h-9 rounded-md border border-input bg-card px-3 text-sm"
        >
          <option value="">All services</option>
          {services
            .filter((s) => s.active)
            .map((s) => (
              <option key={s.id} value={s.slug}>
                {s.name}
              </option>
            ))}
        </select>
        {showStatusFilter && (
          <select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => setParams({ status: e.target.value })}
            className="h-9 rounded-md border border-input bg-card px-3 text-sm"
          >
            <option value="">All statuses</option>
            {STATUS_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {APPOINTMENT_STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        )}
        {showRange && (
          <>
            <Input
              type="date"
              aria-label="From date"
              className="w-40"
              value={from}
              onChange={(e) => setParams({ from: e.target.value })}
            />
            <Input
              type="date"
              aria-label="To date"
              className="w-40"
              value={to}
              onChange={(e) => setParams({ to: e.target.value })}
            />
          </>
        )}
      </div>

      {activeFilters.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
          {activeFilters.map((filter) => (
            <button
              key={filter.key}
              onClick={filter.clear}
              className="inline-flex items-center gap-1 rounded-full bg-muted px-2.5 py-1 text-xs hover:bg-accent"
              aria-label={`Remove filter ${filter.label}`}
            >
              {filter.label} <span aria-hidden>×</span>
            </button>
          ))}
          <button
            className="text-xs font-medium text-primary hover:underline"
            onClick={() => router.replace(`/dashboard/appointments?tab=${tab}`)}
          >
            Clear all
          </button>
        </div>
      )}

      {selected.size > 0 && (
        <div
          className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border bg-sky-50 px-4 py-2.5 text-sm"
          role="status"
        >
          <span className="font-medium">{selected.size} selected</span>
          <Button
            variant="outline"
            className="h-7 px-2.5 text-xs"
            onClick={() => setConfirm({ kind: "bulk", status: "completed", ids: selectedList })}
          >
            Mark complete
          </Button>
          <Button
            variant="outline"
            className="h-7 px-2.5 text-xs"
            onClick={() => setConfirm({ kind: "bulk", status: "no_show", ids: selectedList })}
          >
            Mark no-show
          </Button>
          <button className="text-xs text-muted-foreground hover:underline" onClick={() => setSelected(new Set())}>
            Clear selection
          </button>
        </div>
      )}

      <Card>
        <CardContent className="p-0">
          {loading && !data ? (
            <ListSkeleton />
          ) : error && !data ? (
            <ErrorState message={error} onRetry={refresh} />
          ) : appointments.length === 0 ? (
            <EmptyState
              icon={<CalendarCheck className="h-8 w-8" aria-hidden />}
              title="No appointments here"
              hint="When a caller books a visit, it appears here within seconds."
            />
          ) : (
            <>
              <Table>
                <TableHeader className="hidden md:table-header-group">
                  <TableRow>
                    <TableHead className="w-8" />
                    <TableHead>Time</TableHead>
                    <TableHead>Customer</TableHead>
                    <TableHead>Service</TableHead>
                    <TableHead>Issue / address</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Booked by</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {groups.map((group) => (
                    <GroupRows
                      key={group.date}
                      group={group}
                      tz={tz}
                      eligibleIds={eligibleIds}
                      selected={selected}
                      onSelect={(id, checked) =>
                        setSelected((current) => {
                          const next = new Set(current);
                          if (checked) next.add(id);
                          else next.delete(id);
                          return next;
                        })
                      }
                      onAction={applyStatus}
                    />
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

      <ConfirmDialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        onConfirm={() => void confirmAction()}
        busy={busy}
        destructive={confirm?.kind === "cancel"}
        title={
          confirm?.kind === "cancel"
            ? "Cancel this appointment?"
            : `Mark ${confirm?.ids.length ?? 0} appointment${(confirm?.ids.length ?? 0) === 1 ? "" : "s"} ${
                confirm?.status === "completed" ? "complete" : "no-show"
              }?`
        }
        confirmLabel={confirm?.kind === "cancel" ? "Cancel appointment" : "Apply"}
        message={
          confirm?.kind === "cancel" ? (
            <>
              This cancels the {formatTimeInZone(confirm.appointment.start_at, tz)} visit for{" "}
              {confirm.appointment.customer_name ?? "this customer"}. The time slot becomes available to callers again.
            </>
          ) : (
            `Only past confirmed visits can be changed this way. Future visits and already-final appointments are never included.`
          )
        }
      />
    </div>
  );
}

function GroupRows({
  group,
  tz,
  eligibleIds,
  selected,
  onSelect,
  onAction,
}: {
  group: { date: string; items: Appointment[] };
  tz: string;
  eligibleIds: Set<string>;
  selected: Set<string>;
  onSelect: (id: string, checked: boolean) => void;
  onAction: (appointment: Appointment, status: string) => void;
}) {
  return (
    <>
      <TableRow className="bg-muted/50">
        <TableCell colSpan={8} className="py-2 text-xs font-semibold uppercase tracking-wider text-foreground">
          {formatLocalDate(group.date)}
          <span className="ml-2 font-normal normal-case tracking-normal text-muted-foreground">
            {group.items.length} visit{group.items.length === 1 ? "" : "s"}
          </span>
        </TableCell>
      </TableRow>
      {group.items.map((appointment) => (
        <AppointmentRow
          key={appointment.id}
          appointment={appointment}
          tz={tz}
          selectable={eligibleIds.has(appointment.id)}
          selected={selected.has(appointment.id)}
          onSelect={onSelect}
          onAction={onAction}
        />
      ))}
    </>
  );
}

export default function AppointmentsPage() {
  return (
    <Suspense fallback={<ListSkeleton rows={8} />}>
      <AppointmentsPageInner />
    </Suspense>
  );
}
