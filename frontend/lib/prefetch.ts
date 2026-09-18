// Hover/focus prefetching for sidebar navigation. Each entry reproduces the
// page's default API request and stores the result under the same cache key
// the page's usePolling call uses, so the click renders instantly.

import { api } from "@/lib/api";
import { getCached, prefetch, setCached } from "@/lib/cache";
import { addDays, localToday, mondayOf } from "@/lib/format";
import type { AvailabilityResponse, CallsResponse, Customer, Overview } from "@/types";

export function availabilityWeekStart(): string {
  const tz = getCached<string>("tz") ?? "UTC";
  return mondayOf(localToday(tz));
}

export function prefetchRoute(href: string): void {
  switch (href) {
    case "/dashboard":
      prefetch("overview:7d", async () => {
        const data = await api.get<Overview>("/dashboard/overview?trend_days=7&period=7d");
        setCached("tz", data.meta.timezone);
        return data;
      });
      break;
    case "/dashboard/appointments":
      prefetch("appts:scope=today&limit=50", () => api.get("/appointments?scope=today&limit=50"));
      break;
    case "/dashboard/availability": {
      const weekStart = availabilityWeekStart();
      const from = `${addDays(weekStart, -1)}T00:00:00Z`;
      const to = `${addDays(weekStart, 8)}T00:00:00Z`;
      prefetch(`avail:${weekStart}`, () =>
        api.get<AvailabilityResponse>(
          `/availability?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
        ),
      );
      break;
    }
    case "/dashboard/calls":
      prefetch("calls:limit=25", async () => {
        const data = await api.get<CallsResponse>("/calls?limit=25");
        if (data.timezone) setCached("tz", data.timezone);
        return data.calls;
      });
      break;
    case "/dashboard/customers":
      prefetch("customers:", async () => {
        const data = await api.get<{ customers: Customer[] }>("/customers?limit=25");
        return data.customers;
      });
      break;
    case "/dashboard/services":
      prefetch("services", () => api.get("/services"));
      break;
    case "/dashboard/settings":
      prefetch("business", () => api.get("/business"));
      break;
  }
}
