"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ErrorState, ListSkeleton, PageHeader, PollStatus } from "@/components/states";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Textarea } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api, ApiRequestError } from "@/lib/api";
import type { Business } from "@/types";

export default function SettingsPage() {
  const { toast } = useToast();
  const [business, setBusiness] = useState({ name: "", phone: "", zips: "" });
  const [voice, setVoice] = useState({ assistant_name: "", greeting: "" });
  const [savingBusiness, setSavingBusiness] = useState(false);
  const [savingVoice, setSavingVoice] = useState(false);

  const fetcher = useCallback(() => api.get<{ business: Business }>("/business"), []);
  const { data, loading, error, degraded, refreshing, lastUpdated, refresh } = usePolling(fetcher, 30000, "business");

  useEffect(() => {
    if (!data) return;
    const b = data.business;
    setBusiness({ name: b.name ?? "", phone: b.phone ?? "", zips: (b.service_zip_codes ?? []).join(", ") });
    setVoice({
      assistant_name: b.ai_settings?.assistant_name ?? "",
      greeting: b.ai_settings?.greeting ?? "",
    });
  }, [data]);

  async function saveBusiness(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSavingBusiness(true);
    try {
      const zips = business.zips
        .split(",")
        .map((zip) => zip.trim())
        .filter(Boolean);
      await api.patch("/business", { name: business.name.trim(), phone: business.phone.trim(), service_zip_codes: zips });
      toast("Business details saved.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to save business details.", "error");
    } finally {
      setSavingBusiness(false);
    }
  }

  async function saveVoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSavingVoice(true);
    try {
      await api.patch("/business/voice", {
        assistant_name: voice.assistant_name.trim() || undefined,
        greeting: voice.greeting.trim() || undefined,
      });
      toast("Voice settings synced to the assistant.");
      await refresh();
    } catch (err) {
      toast(err instanceof ApiRequestError ? err.message : "Unable to sync voice settings.", "error");
    } finally {
      setSavingVoice(false);
    }
  }

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;

  const syncStatus = data?.business.voice?.sync_status ?? "synced";

  return (
    <div>
      <PageHeader
        title="Settings"
        description="Business details the receptionist reads on every call."
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} refreshing={refreshing} onRefresh={() => void refresh()} />}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Business</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={saveBusiness} className="flex flex-col gap-4">
              <Field label="Business name" htmlFor="biz-name">
                <Input
                  id="biz-name"
                  value={business.name}
                  onChange={(e) => setBusiness({ ...business, name: e.target.value })}
                  required
                />
              </Field>
              <Field label="Callback phone" htmlFor="biz-phone">
                <Input
                  id="biz-phone"
                  value={business.phone}
                  onChange={(e) => setBusiness({ ...business, phone: e.target.value })}
                />
              </Field>
              <Field label="Service ZIP codes (comma-separated)" htmlFor="biz-zips">
                <Textarea
                  id="biz-zips"
                  value={business.zips}
                  onChange={(e) => setBusiness({ ...business, zips: e.target.value })}
                  placeholder="75201, 75202"
                />
              </Field>
              <div>
                <Button type="submit" disabled={savingBusiness}>
                  {savingBusiness ? "Saving…" : "Save business details"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between gap-2">
            <CardTitle>Voice assistant</CardTitle>
            <Badge variant={syncStatus === "synced" ? "success" : syncStatus === "error" ? "destructive" : "warning"}>
              {syncStatus === "synced" ? "Synced" : syncStatus === "error" ? "Sync failed" : "Syncing"}
            </Badge>
          </CardHeader>
          <CardContent>
            <form onSubmit={saveVoice} className="flex flex-col gap-4">
              <Field label="Assistant name" htmlFor="voice-name">
                <Input
                  id="voice-name"
                  value={voice.assistant_name}
                  onChange={(e) => setVoice({ ...voice, assistant_name: e.target.value })}
                  placeholder="Emily"
                />
              </Field>
              <Field label="Greeting" htmlFor="voice-greeting">
                <Textarea
                  id="voice-greeting"
                  value={voice.greeting}
                  onChange={(e) => setVoice({ ...voice, greeting: e.target.value })}
                  placeholder="Hi, thanks for calling…"
                />
              </Field>
              <p className="text-xs text-muted-foreground">
                Changes are pushed to the live Vapi assistant before being saved here.
              </p>
              <div>
                <Button type="submit" disabled={savingVoice}>
                  {savingVoice ? "Syncing…" : "Save voice settings"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
