"use client";

import { useCallback, useState, type FormEvent } from "react";
import { Wrench } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, PollStatus } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Textarea } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import { titleCase } from "@/lib/format";
import type { Service } from "@/types";

const blank = { name: "", slug: "", description: "", duration_minutes: "120" };

export default function ServicesPage() {
  const { toast } = useToast();
  const [form, setForm] = useState(blank);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);

  const fetcher = useCallback(() => api.get<{ services: Service[] }>("/services"), []);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 5000, "services");

  async function createService(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      await api.post("/services", {
        name: form.name.trim(),
        slug: form.slug.trim(),
        description: form.description.trim(),
        duration_minutes: Number(form.duration_minutes) || 120,
      });
      toast("Service created.");
      setForm(blank);
      setShowForm(false);
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to create the service.", "error");
    } finally {
      setSaving(false);
    }
  }

  async function toggle(service: Service) {
    try {
      await api.patch(`/services/${service.id}`, { active: !service.active });
      toast(`${service.name} ${service.active ? "deactivated" : "activated"}.`);
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to update the service.", "error");
    }
  }

  return (
    <div>
      <PageHeader
        title="Services"
        description="The receptionist only books services listed here."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />
            <Button onClick={() => setShowForm((current) => !current)} variant={showForm ? "outline" : "primary"}>
              {showForm ? "Close form" : "Add service"}
            </Button>
          </div>
        }
      />

      {showForm && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>New service</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={createService} className="grid gap-4 sm:grid-cols-2">
              <Field label="Name" htmlFor="svc-name">
                <Input
                  id="svc-name"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  required
                />
              </Field>
              <Field label="Slug (lowercase_with_underscores)" htmlFor="svc-slug">
                <Input
                  id="svc-slug"
                  value={form.slug}
                  onChange={(e) => setForm({ ...form, slug: e.target.value })}
                  pattern="[a-z0-9_]+"
                  required
                />
              </Field>
              <Field label="Duration (minutes)" htmlFor="svc-duration">
                <Input
                  id="svc-duration"
                  type="number"
                  min={15}
                  max={480}
                  value={form.duration_minutes}
                  onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })}
                  required
                />
              </Field>
              <Field label="Description" htmlFor="svc-description">
                <Textarea
                  id="svc-description"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                />
              </Field>
              <div className="sm:col-span-2">
                <Button type="submit" disabled={saving}>
                  {saving ? "Saving…" : "Create service"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {loading && !data ? (
        <ListSkeleton />
      ) : error && !data ? (
        <ErrorState message={error} onRetry={refresh} />
      ) : !data?.services.length ? (
        <Card>
          <EmptyState
            icon={<Wrench className="h-8 w-8" aria-hidden />}
            title="No services configured"
            hint="Add the services callers can book, such as AC repair or furnace installation."
          />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.services.map((service) => (
            <Card key={service.id}>
              <CardHeader className="flex-row items-start justify-between gap-2">
                <div>
                  <CardTitle>{service.name}</CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">{service.slug}</p>
                </div>
                <Badge variant={service.active ? "success" : "muted"}>{service.active ? "Active" : "Inactive"}</Badge>
              </CardHeader>
              <CardContent>
                <p className="text-sm text-muted-foreground">{service.description || "No description"}</p>
                <div className="mt-3 flex items-center justify-between">
                  <span className="text-sm font-medium">{service.duration_minutes} min</span>
                  <Button variant="outline" onClick={() => void toggle(service)}>
                    {service.active ? "Deactivate" : "Activate"}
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
