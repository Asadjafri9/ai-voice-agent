"use client";

import { useCallback, useState, type FormEvent } from "react";
import { CalendarClock } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, CardContent, Field, Input } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { formatDateTime, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Slot } from "@/types";

type SlotsResponse = { slots: Slot[] };

function localInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export default function AvailabilityPage() {
  const { toast } = useToast();
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setMinutes(0, 0, 0);
  const [form, setForm] = useState({ date: "", start: "09:00", end: "11:00", capacity: "1" });
  const [saving, setSaving] = useState(false);

  const fetcher = useCallback(async () => {
    const from = new Date();
    const to = new Date();
    to.setDate(to.getDate() + 14);
    const data = await api.get<SlotsResponse>(
      `/availability?from=${encodeURIComponent(from.toISOString())}&to=${encodeURIComponent(to.toISOString())}`,
    );
    return data.slots;
  }, []);

  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher);

  async function createSlot(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      const start = new Date(`${form.date}T${form.start}`);
      const end = new Date(`${form.date}T${form.end}`);
      await api.post("/availability", {
        start_at: start.toISOString(),
        end_at: end.toISOString(),
        capacity: Number(form.capacity) || 1,
      });
      toast("Availability window added.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to add the time window.", "error");
    } finally {
      setSaving(false);
    }
  }

  async function toggle(slot: Slot) {
    try {
      await api.patch(`/availability/${slot.id}`, { enabled: !slot.enabled });
      toast(slot.enabled ? "Window disabled." : "Window enabled.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the window.", "error");
    }
  }

  const slots = data ?? [];

  return (
    <div>
      <PageHeader
        title="Availability"
        description="Time windows the receptionist can offer to callers."
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
      />

      <Card className="mb-4">
        <CardContent className="p-5">
          <form onSubmit={createSlot} className="flex flex-wrap items-end gap-3">
            <Field label="Date" htmlFor="slot-date">
              <Input
                id="slot-date"
                type="date"
                min={localInputValue(tomorrow).slice(0, 10)}
                value={form.date}
                onChange={(e) => setForm({ ...form, date: e.target.value })}
                required
              />
            </Field>
            <Field label="From" htmlFor="slot-start">
              <Input
                id="slot-start"
                type="time"
                value={form.start}
                onChange={(e) => setForm({ ...form, start: e.target.value })}
                required
              />
            </Field>
            <Field label="To" htmlFor="slot-end">
              <Input
                id="slot-end"
                type="time"
                value={form.end}
                onChange={(e) => setForm({ ...form, end: e.target.value })}
                required
              />
            </Field>
            <Field label="Capacity" htmlFor="slot-capacity">
              <Input
                id="slot-capacity"
                type="number"
                min={1}
                max={20}
                value={form.capacity}
                onChange={(e) => setForm({ ...form, capacity: e.target.value })}
                required
                className="w-24"
              />
            </Field>
            <Button type="submit" disabled={saving}>
              {saving ? "Adding…" : "Add window"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {loading && !data ? (
        <ListSkeleton />
      ) : error && !data ? (
        <ErrorState message={error} onRetry={refresh} />
      ) : slots.length === 0 ? (
        <Card>
          <EmptyState
            icon={<CalendarClock className="h-8 w-8" aria-hidden />}
            title="No availability windows"
            hint="Add windows above so the receptionist can offer appointment times."
          />
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {slots.map((slot) => (
            <Card key={slot.id} className={cn(!slot.enabled && "opacity-60")}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">{formatDateTime(slot.start_at)}</p>
                    <p className="text-sm text-muted-foreground">
                      {formatTime(slot.start_at)} – {formatTime(slot.end_at)}
                    </p>
                  </div>
                  <Badge variant={slot.remaining > 0 ? "success" : "warning"}>
                    {slot.remaining > 0 ? `${slot.remaining} open` : "Full"}
                  </Badge>
                </div>
                <div className="mt-3 flex items-center justify-between text-sm">
                  <span className="text-muted-foreground">
                    {slot.booked_count}/{slot.capacity} booked
                  </span>
                  <Button variant="outline" onClick={() => void toggle(slot)}>
                    {slot.enabled ? "Disable" : "Enable"}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
