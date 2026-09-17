"use client";

import type { ReactNode } from "react";
import { CircleAlert, Inbox, RefreshCw } from "lucide-react";
import { Badge, Button, Skeleton } from "@/components/ui";
import { titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";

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
  return <Badge variant={outcomeVariants[outcome ?? "unknown"] ?? "muted"}>{titleCase(outcome ?? "in progress")}</Badge>;
}

const statusVariants: Record<string, "success" | "warning" | "destructive" | "muted" | "info"> = {
  confirmed: "success",
  cancelled: "muted",
  completed: "info",
  no_show: "warning",
};

export function StatusBadge({ status }: { status?: string }) {
  return <Badge variant={statusVariants[status ?? ""] ?? "muted"}>{titleCase(status)}</Badge>;
}

export function EmptyState({ title, hint, icon }: { title: string; hint?: string; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 py-12 text-center">
      <div className="text-muted-foreground">{icon ?? <Inbox className="h-8 w-8" aria-hidden />}</div>
      <p className="text-sm font-medium">{title}</p>
      {hint && <p className="max-w-sm text-sm text-muted-foreground">{hint}</p>}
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

export function PollStatus({
  lastUpdated,
  degraded,
}: {
  lastUpdated: Date | null;
  degraded: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
      {degraded && (
        <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-2.5 py-1 font-medium text-amber-800" role="status">
          <CircleAlert className="h-3.5 w-3.5" aria-hidden /> Live updates paused — retrying
        </span>
      )}
      {lastUpdated && (
        <span>
          Last updated {lastUpdated.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" })}
        </span>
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
