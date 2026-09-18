"use client";

import { useCallback, useMemo, useState, type FormEvent } from "react";
import { CalendarClock, ChevronLeft, ChevronRight, CircleAlert, Plus, Repeat } from "lucide-react";
import { ConfirmDialog, Dialog } from "@/components/dialog";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus, SlotBadge } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Button, Card, CardContent, Field, Input } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { getCached, prefetch, setCached } from "@/lib/cache";
import { addDays, formatLocalDate, formatSlotRange, localDateOf, localToday, mondayOf, tzName } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AvailabilityResponse, RepeatingPreview, Service, Slot, SlotState } from "@/types";
import { useEffect } from "react";

const WEEKDAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
const WEEKDAY_LABELS: Record<string, string> = {
  mon: "Mon",
  tue: "Tue",
  wed: "Wed",
  thu: "Thu",
  fri: "Fri",
  sat: "Sat",
  sun: "Sun",
};

/** "09:00" -> "9:00 AM" */
function prettyTime(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${suffix}`;
}

function stateOf(slot: Slot): SlotState {
  return slot.state ?? (slot.enabled === false ? "closed" : slot.remaining <= 0 ? "full" : "open");
}

export default function AvailabilityPage() {
  const { toast } = useToast();
  const [tz, setTz] = useState(() => getCached<string>("tz") ?? "UTC");
  const [anchor, setAnchor] = useState<string | null>(null); // week anchor (local date)
  const [view, setView] = useState<"week" | "agenda">("week");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectMode, setSelectMode] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [addDate, setAddDate] = useState<string | null>(null);
  const [repeatOpen, setRepeatOpen] = useState(false);
  const [detailSlot, setDetailSlot] = useState<Slot | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Slot | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);

  useEffect(() => {
    api.get<{ services: Service[] }>("/services").then((r) => setServices(r.services)).catch(() => {});
  }, []);

  // The displayed week: Monday..Sunday around `anchor` in business-local dates.
  const weekStart = useMemo(() => {
    const base = anchor ?? localToday(tz);
    return mondayOf(base);
  }, [anchor, tz]);
  const weekDates = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart, i)), [weekStart]);

  // Fetch one extra day on each side; grouping is by backend-computed local_date.
  const fetchWeek = useCallback(
    (ws: string) =>
      api.get<AvailabilityResponse>(
        `/availability?from=${encodeURIComponent(`${addDays(ws, -1)}T00:00:00Z`)}&to=${encodeURIComponent(`${addDays(ws, 8)}T00:00:00Z`)}`,
      ),
    [],
  );

  const fetcher = useCallback(async () => {
    const data = await fetchWeek(weekStart);
    setTz(data.timezone);
    setCached("tz", data.timezone);
    setSelected(new Set());
    return data;
  }, [weekStart, fetchWeek]);

  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 0, `avail:${weekStart}`);

  // Warm the previous/next week in the background so week navigation renders
  // from cache instead of falling back to the skeleton while it fetches.
  useEffect(() => {
    if (!data) return;
    for (const ws of [addDays(weekStart, -7), addDays(weekStart, 7)]) {
      if (!getCached(`avail:${ws}`)) prefetch(`avail:${ws}`, () => fetchWeek(ws));
    }
  }, [data, weekStart, fetchWeek]);

  const slots = (data?.slots ?? []).filter((s) => weekDates.includes(s.local_date ?? ""));
  const byDate = useMemo(() => {
    const map = new Map<string, Slot[]>();
    for (const slot of slots) {
      const key = slot.local_date!;
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(slot);
    }
    return map;
  }, [slots]);

  const zoneName = tzName(data?.timezone ?? tz) || data?.timezone || "";
  const todayLocal = localToday(data?.timezone ?? tz);

  function toggleSelect(id: string, checked: boolean) {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  async function bulkSetEnabled(enabled: boolean) {
    setBulkBusy(true);
    try {
      const results = await Promise.allSettled(
        [...selected].map((id) => api.patch(`/availability/${id}`, { enabled })),
      );
      const failed = results.filter((r) => r.status === "rejected").length;
      toast(
        failed
          ? `${selected.size - failed} updated, ${failed} failed.`
          : enabled
            ? `${selected.size} slot${selected.size === 1 ? "" : "s"} reopened.`
            : `${selected.size} slot${selected.size === 1 ? "" : "s"} closed to new bookings.`,
        failed ? "error" : "success",
      );
      setSelected(new Set());
      await refresh();
    } finally {
      setBulkBusy(false);
    }
  }

  const STATE_DOT: Record<SlotState, string> = {
    open: "bg-emerald-500",
    full: "bg-amber-500",
    closed: "bg-gray-400",
  };

  function SlotBlock({ slot }: { slot: Slot }) {
    const state = stateOf(slot);
    return (
      <button
        onClick={() => setDetailSlot(slot)}
        className={cn(
          "flex w-full items-center justify-between gap-1.5 rounded-md px-1.5 py-1 text-left text-xs transition-colors hover:bg-accent",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          state === "closed" && "opacity-60",
        )}
        title={`${slot.label} — ${state}${slot.booked_count ? `, ${slot.booked_count}/${slot.capacity} booked` : ""}`}
      >
        <span className="flex min-w-0 items-center gap-1.5 font-medium tabular-nums">
          <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", STATE_DOT[state])} aria-hidden />
          <span className="whitespace-nowrap">{formatSlotRange(slot.start_at, slot.end_at, data?.timezone ?? tz)}</span>
        </span>
        <span className="shrink-0 text-muted-foreground tabular-nums">{slot.booked_count}/{slot.capacity}</span>
      </button>
    );
  }

  return (
    <div>
      <PageHeader
        title="Availability"
        description="Open times are what the AI receptionist offers callers booking an appointment. Closing a time stops new bookings; existing bookings stay."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
            <Button variant="outline" onClick={() => setRepeatOpen(true)}>
              <Repeat className="h-4 w-4" aria-hidden /> Repeating schedule
            </Button>
            <Button onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden /> Add availability
            </Button>
          </div>
        }
      />

      <p className="-mt-4 mb-4 text-sm text-muted-foreground">
        All times are shown in {zoneName} ({data?.timezone ?? tz}).
      </p>

      {data && (
        <Card className="mb-4">
          <CardContent className="flex flex-wrap items-center gap-x-6 gap-y-2 p-4 text-sm">
            {data.health.low_coverage && (
              <span className="inline-flex items-center gap-1.5 font-medium text-amber-800">
                <CircleAlert className="h-4 w-4" aria-hidden /> Low coverage — add open times soon
              </span>
            )}
            <span>
              <span className="text-muted-foreground">Next open time:</span>{" "}
              {data.health.next_open ? data.health.next_open.label : "none"}
            </span>
            <span>
              <span className="text-muted-foreground">Open slots next 7 days:</span>{" "}
              <span className="tabular-nums">{data.health.open_slots_7d}</span>
            </span>
            <span>
              <span className="text-muted-foreground">Days with no availability:</span>{" "}
              <span className="tabular-nums">{data.health.days_without_availability.length}</span>
            </span>
          </CardContent>
        </Card>
      )}

      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            className="h-8 px-2"
            aria-label="Previous week"
            onClick={() => setAnchor(addDays(weekStart, -7))}
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </Button>
          <Button variant="outline" className="h-8" onClick={() => setAnchor(null)}>
            This week
          </Button>
          <Button
            variant="outline"
            className="h-8 px-2"
            aria-label="Next week"
            onClick={() => setAnchor(addDays(weekStart, 7))}
          >
            <ChevronRight className="h-4 w-4" aria-hidden />
          </Button>
          <span className="ml-2 text-sm font-medium">
            {formatLocalDate(weekStart)} – {formatLocalDate(addDays(weekStart, 6))}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant={selectMode ? "primary" : "outline"}
            className="h-8"
            onClick={() => {
              setSelectMode((v) => !v);
              setSelected(new Set());
            }}
          >
            {selectMode ? "Done" : "Select"}
          </Button>
          <div className="flex items-center gap-1 rounded-lg border p-0.5" role="tablist" aria-label="Availability view">
          {(["week", "agenda"] as const).map((option) => (
            <button
              key={option}
              role="tab"
              aria-selected={view === option}
              onClick={() => setView(option)}
              className={cn(
                "rounded-md px-3 py-1 text-sm font-medium capitalize",
                view === option ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {option}
            </button>
          ))}
          </div>
        </div>
      </div>

      {selected.size > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-xl border bg-sky-50 px-4 py-2.5 text-sm" role="status">
          <span className="font-medium">{selected.size} selected</span>
          <Button variant="outline" className="h-7 px-2.5 text-xs" disabled={bulkBusy} onClick={() => void bulkSetEnabled(false)}>
            Close selected
          </Button>
          <Button variant="outline" className="h-7 px-2.5 text-xs" disabled={bulkBusy} onClick={() => void bulkSetEnabled(true)}>
            Reopen selected
          </Button>
          <button className="text-xs text-muted-foreground hover:underline" onClick={() => setSelected(new Set())}>
            Clear selection
          </button>
        </div>
      )}

      {loading && !data ? (
        <ListSkeleton rows={6} />
      ) : error && !data ? (
        <ErrorState message={error} onRetry={refresh} />
      ) : slots.length === 0 ? (
        <Card>
          <EmptyState
            icon={<CalendarClock className="h-8 w-8" aria-hidden />}
            title="No availability this week"
            hint="Add a window or create a repeating schedule so the receptionist can offer times."
            action={
              <div className="mt-2 flex gap-2">
                <Button variant="outline" onClick={() => setAddOpen(true)}>Add availability</Button>
                <Button variant="ghost" onClick={() => setRepeatOpen(true)}>Repeating schedule</Button>
              </div>
            }
          />
        </Card>
      ) : view === "week" ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
          {weekDates.map((date) => {
            const daySlots = byDate.get(date) ?? [];
            const open = daySlots.filter((s) => stateOf(s) === "open").length;
            const full = daySlots.filter((s) => stateOf(s) === "full").length;
            return (
              <section key={date} aria-label={formatLocalDate(date)} className="rounded-xl border bg-card p-2 shadow-card">
                <header className="flex items-center justify-between px-1 pb-2">
                  <div>
                    <p className={cn("text-sm font-semibold", date === todayLocal && "text-primary")}>
                      {WEEKDAY_LABELS[WEEKDAY_NAMES[(new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7]]}
                    </p>
                    <p className="text-xs text-muted-foreground">{formatLocalDate(date).split(", ")[1]}</p>
                  </div>
                  <button
                    aria-label={`Add availability on ${formatLocalDate(date)}`}
                    className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
                    onClick={() => {
                      setAddDate(date);
                      setAddOpen(true);
                    }}
                  >
                    <Plus className="h-4 w-4" aria-hidden />
                  </button>
                </header>
                <p className="px-1 pb-1.5 text-xs">
                  {daySlots.length === 0 ? (
                    <span className="text-muted-foreground">No times</span>
                  ) : (
                    <>
                      <span className="font-medium text-emerald-700">{open} open</span>
                      {full > 0 && <span className="font-medium text-amber-700"> · {full} full</span>}
                    </>
                  )}
                </p>
                <div className="flex flex-col gap-1.5">
                  {daySlots.length === 0 && (
                    <button
                      onClick={() => {
                        setAddDate(date);
                        setAddOpen(true);
                      }}
                      className="rounded-md border border-dashed py-4 text-xs text-muted-foreground transition-colors hover:border-primary hover:text-primary"
                    >
                      + Add times
                    </button>
                  )}
                  {daySlots.map((slot) => (
                    <div key={slot.id} className="flex items-center gap-1">
                      {selectMode && (
                        <input
                          type="checkbox"
                          className="h-3.5 w-3.5 shrink-0 accent-primary"
                          checked={selected.has(slot.id)}
                          onChange={(e) => toggleSelect(slot.id, e.target.checked)}
                          aria-label={`Select slot ${slot.label}`}
                        />
                      )}
                      <SlotBlock slot={slot} />
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      ) : (
        <Card>
          <CardContent className="p-0">
            {weekDates
              .filter((date) => (byDate.get(date) ?? []).length > 0)
              .map((date) => {
                const daySlots = byDate.get(date)!;
                const open = daySlots.filter((s) => stateOf(s) === "open").length;
                const full = daySlots.filter((s) => stateOf(s) === "full").length;
                return (
                  <div key={date} className="border-b last:border-0">
                    <p className="bg-muted/40 px-4 py-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      {formatLocalDate(date)} · {open} open{full ? ` · ${full} full` : ""}
                    </p>
                    <ul className="divide-y">
                      {daySlots.map((slot) => (
                        <li key={slot.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                          {selectMode && (
                            <input
                              type="checkbox"
                              className="h-4 w-4 accent-primary"
                              checked={selected.has(slot.id)}
                              onChange={(e) => toggleSelect(slot.id, e.target.checked)}
                              aria-label={`Select slot ${slot.label}`}
                            />
                          )}
                          <button
                            className="flex flex-1 items-center justify-between gap-3 text-left"
                            onClick={() => setDetailSlot(slot)}
                          >
                            <span className="font-medium tabular-nums">{slot.label}</span>
                            <span className="flex items-center gap-3">
                              <span className="text-xs text-muted-foreground tabular-nums">
                                {slot.booked_count}/{slot.capacity} booked
                              </span>
                              <SlotBadge state={stateOf(slot)} />
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
          </CardContent>
        </Card>
      )}

      <AddSlotDialog
        open={addOpen}
        onClose={() => setAddOpen(false)}
        defaultDate={addDate}
        tz={data?.timezone ?? tz}
        zoneName={zoneName}
        minDate={todayLocal}
        onCreated={async () => {
          setAddOpen(false);
          toast("Availability added.");
          await refresh();
        }}
      />

      <RepeatingDialog
        open={repeatOpen}
        onClose={() => setRepeatOpen(false)}
        tz={data?.timezone ?? tz}
        zoneName={zoneName}
        services={services}
        onCreated={async (created) => {
          setRepeatOpen(false);
          toast(`${created} slot${created === 1 ? "" : "s"} created.`);
          await refresh();
        }}
      />

      <SlotDetailDialog
        slot={detailSlot}
        tz={data?.timezone ?? tz}
        onClose={() => setDetailSlot(null)}
        onChanged={async () => {
          setDetailSlot(null);
          await refresh();
        }}
        onDelete={(slot) => {
          setDetailSlot(null);
          setDeleteTarget(slot);
        }}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (!deleteTarget) return;
          try {
            await api.del(`/availability/${deleteTarget.id}`);
            toast("Slot deleted.");
            setDeleteTarget(null);
            await refresh();
          } catch (err) {
            toast(err instanceof ApiRequestError ? err.message : "Unable to delete the slot.", "error");
            setDeleteTarget(null);
          }
        }}
        title="Delete this time slot?"
        confirmLabel="Delete slot"
        destructive
        message={deleteTarget ? `This permanently removes ${deleteTarget.label}. This cannot be undone.` : ""}
      />
    </div>
  );
}

function AddSlotDialog({
  open,
  onClose,
  defaultDate,
  tz,
  zoneName,
  minDate,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  defaultDate?: string | null;
  tz: string;
  zoneName: string;
  minDate: string;
  onCreated: () => Promise<void>;
}) {
  const { toast } = useToast();
  const [form, setForm] = useState({ date: "", start: "09:00", end: "11:00", capacity: "1" });
  const [saving, setSaving] = useState(false);
  const [outsideHours, setOutsideHours] = useState(false);

  useEffect(() => {
    if (open) {
      setForm({ date: defaultDate ?? "", start: "09:00", end: "11:00", capacity: "1" });
      setOutsideHours(false);
    }
  }, [open, defaultDate]);

  const preview =
    form.date && form.start && form.end
      ? `Callers can book ${formatLocalDate(form.date)}, ${prettyTime(form.start)}–${prettyTime(form.end)} ${zoneName}.`
      : null;

  async function submit(allowOutside: boolean) {
    setSaving(true);
    try {
      await api.post("/availability", {
        date: form.date,
        start_time: form.start,
        end_time: form.end,
        capacity: Number(form.capacity) || 1,
        allow_outside_hours: allowOutside,
      });
      await onCreated();
    } catch (err) {
      if (err instanceof ApiRequestError && err.code === "OUTSIDE_WORKING_HOURS") {
        setOutsideHours(true);
      } else {
        toast(err instanceof ApiRequestError ? err.message : "Unable to add the time window.", "error");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Add availability"
      description={`Enter times in ${zoneName} — never your computer's timezone.`}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          {outsideHours ? (
            <Button variant="primary" disabled={saving} onClick={() => void submit(true)}>
              {saving ? "Adding…" : "Create anyway"}
            </Button>
          ) : (
            <Button variant="primary" disabled={saving || !form.date} onClick={() => void submit(false)}>
              {saving ? "Adding…" : "Add window"}
            </Button>
          )}
        </>
      }
    >
      <form
        className="flex flex-col gap-3"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          void submit(outsideHours);
        }}
      >
        <Field label="Date" htmlFor="slot-date">
          <Input
            id="slot-date"
            type="date"
            min={minDate}
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
            required
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Start time" htmlFor="slot-start">
            <Input
              id="slot-start"
              type="time"
              value={form.start}
              onChange={(e) => setForm({ ...form, start: e.target.value })}
              required
            />
          </Field>
          <Field label="End time" htmlFor="slot-end">
            <Input
              id="slot-end"
              type="time"
              value={form.end}
              onChange={(e) => setForm({ ...form, end: e.target.value })}
              required
            />
          </Field>
        </div>
        <Field label="Capacity (bookings allowed)" htmlFor="slot-capacity">
          <Input
            id="slot-capacity"
            type="number"
            min={1}
            max={20}
            value={form.capacity}
            onChange={(e) => setForm({ ...form, capacity: e.target.value })}
            required
            className="w-28"
          />
        </Field>
        <p className="text-xs text-muted-foreground">Timezone: {zoneName} ({tz})</p>
        {preview && <p className="rounded-lg bg-muted px-3 py-2 text-sm">{preview}</p>}
        {outsideHours && (
          <p className="rounded-lg border border-amber-300/60 bg-amber-50 px-3 py-2 text-sm text-amber-900" role="alert">
            This window is outside the business's working hours. Create it anyway?
          </p>
        )}
        <button type="submit" className="hidden" aria-hidden />
      </form>
    </Dialog>
  );
}

function RepeatingDialog({
  open,
  onClose,
  tz,
  zoneName,
  services,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  tz: string;
  zoneName: string;
  services: Service[];
  onCreated: (created: number) => Promise<void>;
}) {
  const { toast } = useToast();
  const minDuration = Math.min(...services.filter((s) => s.active).map((s) => s.duration_minutes), 480) || 120;
  const [form, setForm] = useState({
    weekdays: ["mon", "tue", "wed", "thu", "fri"] as string[],
    start: "08:00",
    end: "18:00",
    minutes: String(minDuration),
    capacity: "1",
    weeks: "4",
  });
  const [preview, setPreview] = useState<RepeatingPreview | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setPreview(null);
      setForm((f) => ({ ...f, minutes: String(minDuration) }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function toggleWeekday(day: string) {
    setForm((f) => ({
      ...f,
      weekdays: f.weekdays.includes(day) ? f.weekdays.filter((d) => d !== day) : [...f.weekdays, day],
    }));
  }

  const body = {
    weekdays: form.weekdays,
    start_time: form.start,
    end_time: form.end,
    slot_minutes: Number(form.minutes) || minDuration,
    capacity: Number(form.capacity) || 1,
    weeks: Number(form.weeks) || 4,
  };

  async function loadPreview() {
    setBusy(true);
    try {
      setPreview(await api.post<RepeatingPreview>("/availability/repeating/preview", body));
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to preview.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function createAll() {
    setBusy(true);
    try {
      const result = await api.post<{ created: number }>("/availability/repeating", body);
      await onCreated(result.created);
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to create slots.", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Create repeating schedule"
      description={`Weekly working hours in ${zoneName}. Existing slots are never duplicated.`}
      wide
      footer={
        preview ? (
          <>
            <Button variant="outline" onClick={() => setPreview(null)} disabled={busy}>
              Back
            </Button>
            <Button onClick={() => void createAll()} disabled={busy || preview.create.length === 0}>
              {busy ? "Creating…" : `Create ${preview.create.length} slot${preview.create.length === 1 ? "" : "s"}`}
            </Button>
          </>
        ) : (
          <>
            <Button variant="outline" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void loadPreview()} disabled={busy || form.weekdays.length === 0}>
              {busy ? "Checking…" : "Preview slots"}
            </Button>
          </>
        )
      }
    >
      {!preview ? (
        <div className="flex flex-col gap-4">
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">Weekdays</legend>
            <div className="flex flex-wrap gap-2">
              {WEEKDAY_NAMES.map((day) => (
                <label
                  key={day}
                  className={cn(
                    "flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm",
                    form.weekdays.includes(day) && "border-primary bg-primary/10",
                  )}
                >
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-primary"
                    checked={form.weekdays.includes(day)}
                    onChange={() => toggleWeekday(day)}
                  />
                  {WEEKDAY_LABELS[day]}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Working hours from" htmlFor="rep-start">
              <Input id="rep-start" type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
            </Field>
            <Field label="Working hours to" htmlFor="rep-end">
              <Input id="rep-end" type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} />
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Slot length (min)" htmlFor="rep-minutes">
              <Input
                id="rep-minutes"
                type="number"
                min={15}
                max={480}
                step={15}
                value={form.minutes}
                onChange={(e) => setForm({ ...form, minutes: e.target.value })}
              />
            </Field>
            <Field label="Capacity" htmlFor="rep-capacity">
              <Input
                id="rep-capacity"
                type="number"
                min={1}
                max={20}
                value={form.capacity}
                onChange={(e) => setForm({ ...form, capacity: e.target.value })}
              />
            </Field>
            <Field label="Weeks ahead" htmlFor="rep-weeks">
              <Input
                id="rep-weeks"
                type="number"
                min={1}
                max={12}
                value={form.weeks}
                onChange={(e) => setForm({ ...form, weeks: e.target.value })}
              />
            </Field>
          </div>
          <p className="text-xs text-muted-foreground">
            Times are interpreted in {zoneName} ({tz}). Slot length defaults to your shortest active service (
            {minDuration} min).
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-3 text-sm">
          <p>
            <span className="font-medium">{preview.create.length}</span> new slots will be created
            {preview.skipped.length > 0 && (
              <>
                , <span className="font-medium">{preview.skipped.length}</span> already exist or are in the past
              </>
            )}
            {preview.conflicts.length > 0 && (
              <>
                , <span className="font-medium text-amber-800">{preview.conflicts.length}</span> conflict with existing
                slots
              </>
            )}
            .
          </p>
          {preview.conflicts.length > 0 && (
            <div className="rounded-lg border border-amber-300/60 bg-amber-50 p-3">
              <p className="mb-1 font-medium text-amber-900">Conflicts (skipped)</p>
              <ul className="max-h-32 space-y-0.5 overflow-y-auto text-amber-900">
                {preview.conflicts.map((c) => (
                  <li key={c.start_at}>{c.label}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="rounded-lg border p-3">
            <p className="mb-1 font-medium">Will be created</p>
            <ul className="max-h-48 space-y-0.5 overflow-y-auto text-muted-foreground">
              {preview.create.map((c) => (
                <li key={c.start_at}>{c.label}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </Dialog>
  );
}

function SlotDetailDialog({
  slot,
  tz,
  onClose,
  onChanged,
  onDelete,
}: {
  slot: Slot | null;
  tz: string;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onDelete: (slot: Slot) => void;
}) {
  const { toast } = useToast();
  const [capacity, setCapacity] = useState("1");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (slot) setCapacity(String(slot.capacity));
  }, [slot]);

  if (!slot) return null;
  const state = stateOf(slot);
  const isFuture = new Date(slot.start_at).getTime() > Date.now();
  const canDelete = slot.booked_count === 0 && isFuture;

  async function patch(payload: Record<string, unknown>) {
    if (!slot) return;
    setBusy(true);
    try {
      await api.patch(`/availability/${slot.id}`, payload);
      toast("Slot updated.");
      await onChanged();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the slot.", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={slot !== null}
      onClose={onClose}
      title={slot.label ?? "Availability slot"}
      description={`${slot.booked_count} of ${slot.capacity} booked`}
      footer={
        <>
          {canDelete && (
            <Button variant="destructive" disabled={busy} onClick={() => onDelete(slot)}>
              Delete slot
            </Button>
          )}
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Done
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4 text-sm">
        <div className="flex items-center gap-2">
          <SlotBadge state={state} />
          {state === "full" && <span className="text-muted-foreground">Capacity reached — callers can't book this time.</span>}
          {state === "closed" && (
            <span className="text-muted-foreground">Closed to new bookings — existing appointments are unaffected.</span>
          )}
        </div>

        {isFuture && (
          <div className="flex items-end gap-2">
            <Field label="Capacity" htmlFor="detail-capacity">
              <Input
                id="detail-capacity"
                type="number"
                min={slot.booked_count || 1}
                max={20}
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
                className="w-24"
              />
            </Field>
            <Button
              variant="outline"
              disabled={busy || Number(capacity) === slot.capacity}
              onClick={() => void patch({ capacity: Number(capacity) })}
            >
              Save capacity
            </Button>
          </div>
        )}
        {slot.booked_count > 0 && (
          <p className="text-xs text-muted-foreground">
            Capacity can't go below {slot.booked_count} existing booking{slot.booked_count === 1 ? "" : "s"}.
          </p>
        )}

        <div className="border-t pt-3">
          {slot.enabled ? (
            <Button variant="outline" disabled={busy} onClick={() => void patch({ enabled: false })}>
              Close to new bookings
            </Button>
          ) : (
            <Button variant="outline" disabled={busy} onClick={() => void patch({ enabled: true })}>
              Reopen to bookings
            </Button>
          )}
          {slot.booked_count > 0 && slot.enabled && (
            <p className="mt-1.5 text-xs text-muted-foreground">
              Closing is the safe way to stop new bookings — it never cancels existing appointments.
            </p>
          )}
        </div>
        {!canDelete && (
          <p className="text-xs text-muted-foreground">
            {slot.booked_count > 0
              ? "Slots with bookings can't be deleted — close it instead."
              : "Only future slots can be deleted."}
          </p>
        )}
      </div>
    </Dialog>
  );
}
