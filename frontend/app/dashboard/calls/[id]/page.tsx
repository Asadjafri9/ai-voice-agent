"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { EmptyState, ErrorState, ListSkeleton, OutcomeBadge, PageHeader, PollStatus } from "@/components/states";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { usePolling } from "@/hooks/use-polling";
import { api } from "@/lib/api";
import { formatDateTime, formatDuration, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { CallDetail } from "@/types";

function transcriptLines(transcript?: string): { role: string; text: string }[] {
  if (!transcript) return [];
  return transcript
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const match = line.match(/^([A-Za-z ]+):\s*(.*)$/);
      return match ? { role: match[1], text: match[2] } : { role: "", text: line };
    });
}

export default function CallDetailPage() {
  const { id } = useParams<{ id: string }>();

  const fetcher = useCallback(() => api.get<CallDetail>(`/calls/${id}`), [id]);
  const { data, loading, error, degraded, lastUpdated, refresh } = usePolling(fetcher);

  if (loading && !data) return <ListSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={refresh} />;
  if (!data) return null;

  const { call, appointment, derived_outcome } = data;
  const lines = transcriptLines(call.transcript);
  const messages = call.messages?.filter((m) => m.message || m.content) ?? [];

  return (
    <div>
      <Link
        href="/dashboard/calls"
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to calls
      </Link>

      <PageHeader
        title={call.caller_phone ?? "Call detail"}
        description={formatDateTime(call.started_at)}
        actions={<PollStatus lastUpdated={lastUpdated} degraded={degraded} />}
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Outcome</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 text-sm">
            <div className="flex items-center gap-2">
              <OutcomeBadge outcome={derived_outcome || call.outcome} />
              {call.outcome && call.outcome !== derived_outcome && (
                <span className="text-xs text-muted-foreground">(reported: {titleCase(call.outcome)})</span>
              )}
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
              <dt className="text-muted-foreground">Duration</dt>
              <dd>{formatDuration(call.duration_seconds)}</dd>
              <dt className="text-muted-foreground">Intent</dt>
              <dd>{titleCase(call.intent)}</dd>
              <dt className="text-muted-foreground">Ended</dt>
              <dd>{formatDateTime(call.ended_at)}</dd>
              <dt className="text-muted-foreground">End reason</dt>
              <dd>{titleCase(call.ended_reason)}</dd>
            </dl>
            {appointment && (
              <Link
                href={`/dashboard/appointments/${appointment.id}`}
                className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
              >
                View booked appointment <ArrowRight className="h-3.5 w-3.5" aria-hidden />
              </Link>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Summary</CardTitle>
          </CardHeader>
          <CardContent>
            {call.summary ? (
              <p className="text-sm leading-relaxed">{call.summary}</p>
            ) : (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Badge variant="muted">{call.summary_status === "pending" ? "Processing" : "Unavailable"}</Badge>
                {call.summary_status === "pending" && "The call summary is being generated."}
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Transcript</CardTitle>
        </CardHeader>
        <CardContent>
          {lines.length > 0 ? (
            <ol className="flex flex-col gap-3">
              {lines.map((line, index) => {
                const isCaller = /customer|user|caller/i.test(line.role);
                return (
                  <li key={index} className={cn("flex", isCaller ? "justify-start" : "justify-end")}>
                    <div
                      className={cn(
                        "max-w-[80%] rounded-lg px-3 py-2 text-sm leading-relaxed",
                        isCaller ? "bg-muted" : "bg-primary/10",
                      )}
                    >
                      {line.role && (
                        <p className="mb-0.5 text-xs font-medium text-muted-foreground">{line.role}</p>
                      )}
                      <p>{line.text}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : messages.length > 0 ? (
            <ol className="flex flex-col gap-3">
              {messages.map((message, index) => {
                const text = message.message ?? message.content ?? "";
                const isCaller = message.role === "user";
                return (
                  <li key={index} className={cn("flex", isCaller ? "justify-start" : "justify-end")}>
                    <div
                      className={cn(
                        "max-w-[80%] rounded-lg px-3 py-2 text-sm leading-relaxed",
                        isCaller ? "bg-muted" : "bg-primary/10",
                      )}
                    >
                      <p className="mb-0.5 text-xs font-medium text-muted-foreground">
                        {isCaller ? "Caller" : "Receptionist"}
                      </p>
                      <p>{text}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <EmptyState
              title="No transcript available"
              hint="The transcript appears here once the call has been transcribed."
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
