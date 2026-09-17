"use client";

import { useEffect, useState, type ReactNode } from "react";
import { CircleAlert, Inbox, RefreshCw } from "lucide-react";
import { Badge, Button, Skeleton } from "@/components/ui";
import { outcomeLabel, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { SlotState } from "@/types";

const outcomeVariants: Record<string, "success" | "warning" | "destructive" | "muted" | "info" | "default"> = {
  appointment_booked: "success",
  information_only: "info",
  unsupported_service_area: "warning",
  no_available_slot: "warning",
  caller_disconnected: "muted",
  booking_failed: "destructive",
  safety_redirect: "destructive",
  unknown: "muted",
};

export function OutcomeBadge({ outcome }: { outcome?: string }) {
  return <Badge variant={outcomeVariants[outcome ?? "unknown"] ?? "muted"}>{outcomeLabel(outcome)}</Badge>;
}

const statusVariants: Record<string, "success" | "warning" | "destructive" | "muted" | "info"> = {
  confirmed: "success",
  cancelled: "muted",
  completed: "info",
  no_show: "warning",
};

const STATUS_LABELS: Record<string, string> = {
  confirmed: "Confirmed",
  cancelled: "Cancelled",
  completed: "Completed",
  no_show: "No-show",
};

export function StatusBadge({ status }: { status?: string }) {
  return <Badge variant={statusVariants[status ?? ""] ?? "muted"}>{STATUS_LABELS[status ?? ""] ?? titleCase(status)}</Badge>;
}

const slotStateVariants: Record<SlotState, "success" | "warning" | "muted"> = {
  open: "success",
  full: "warning",
  closed: "muted",
};

const slotStateLabels: Record<SlotState, string> = {
  open: "Open",
  full: "Full",
  closed: "Closed",
};

export function SlotBadge({ state }: { state?: SlotState }) {
  const resolved = state ?? "open";
  return <Badge variant={slotStateVariants[resolved]}>{slotStateLabels[resolved]}</Badge>;
}

export function EmptyState({ title, hint, icon, action }: { title: string; hint?: string; icon?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 py-12 text-center">
      <div className="text-muted-foreground">{icon ?? <Inbox className="h-8 w-8" aria-hidden />}</div>
      <p className="text-sm font-medium">{title}</p>
      {hint && <p className="max-w-sm text-sm text-muted-foreground">{hint}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 py-12 text-center" role="alert">
      <CircleAlert className="h-8 w-8 text-destructive" aria-hidden />
      <p className="text-sm font-medium">{message}</p>
      {onRetry && (
        <Button variant="outline" onClick={onRetry}>
          <RefreshCw className="h-4 w-4" aria-hidden /> Retry
        </Button>
      )}
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

/**
 * One calm update state instead of a ticking seconds timestamp:
 * "Updated just now", "Updating…", or "Updates paused — Retry".
 */
export function PollStatus({
  lastUpdated,
  degraded,
  refreshing = false,
  onRefresh,
}: {
  lastUpdated: Date | null;
  degraded: boolean;
  refreshing?: boolean;
  onRefresh?: () => void;
}) {
  const [, setTick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setTick((n) => n + 1), 10000);
    return () => clearInterval(timer);
  }, []);

  const ago = lastUpdated ? Math.max(0, Math.round((Date.now() - lastUpdated.getTime()) / 1000)) : null;
  const label =
    ago === null ? null : ago < 10 ? "Updated just now" : ago < 60 ? `Updated ${ago}s ago` : `Updated ${Math.floor(ago / 60)}m ago`;

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
      {degraded ? (
        <span
          className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-2.5 py-1 font-medium text-amber-800"
          role="status"
        >
          <CircleAlert className="h-3.5 w-3.5" aria-hidden /> Updates paused
        </span>
      ) : (
        <span role="status" className="inline-flex items-center gap-1.5">
          <span className="relative flex h-1.5 w-1.5" aria-hidden>
            <span className={cn("absolute h-full w-full rounded-full bg-emerald-400", refreshing && "animate-ping")} />
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          </span>
          {refreshing ? "Updating…" : label ? `${label} · auto` : "Live"}
        </span>
      )}
      {onRefresh && (
        <Button variant="ghost" className="h-7 px-2 text-xs" onClick={onRefresh} aria-label="Refresh now">
          <RefreshCw className={cn("h-3.5 w-3.5", refreshing && "animate-spin")} aria-hidden />
          {degraded ? "Retry" : "Refresh"}
        </Button>
      )}
    </div>
  );
}

export function ListSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-3 p-4" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <Skeleton key={index} className={cn("h-10", index % 2 === 0 ? "w-full" : "w-11/12")} />
      ))}
    </div>
  );
}
