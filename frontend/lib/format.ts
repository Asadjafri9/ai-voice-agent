import type { Address } from "@/types";

export function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function formatTime(iso?: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export function formatDuration(seconds?: number | null): string {
  if (seconds == null) return "—";
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return minutes > 0 ? `${minutes}m ${rest}s` : `${rest}s`;
}

export function titleCase(value?: string | null): string {
  if (!value) return "—";
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function formatPercent(rate: number): string {
  return `${Math.round(rate * 100)}%`;
}

export function formatAddress(address?: Address | null): string {
  if (!address) return "—";
  const postal = address.zip_code ?? address.zip;
  const parts = [address.street, [address.city, address.state].filter(Boolean).join(", "), postal].filter(Boolean);
  return parts.length ? parts.join(" ") : "—";
}

// --- Business-timezone helpers ------------------------------------------------
// Every scheduling surface renders in the business timezone, never the
// administrator's browser timezone.

export function tzName(tz?: string | null): string {
  if (!tz) return "";
  try {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: tz, timeZoneName: "longGeneric" }).formatToParts(new Date());
    return parts.find((p) => p.type === "timeZoneName")?.value ?? tz;
  } catch {
    return tz;
  }
}

export function tzShort(tz?: string | null): string {
  if (!tz) return "";
  try {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: tz, timeZoneName: "short" }).formatToParts(new Date());
    return parts.find((p) => p.type === "timeZoneName")?.value ?? tz;
  } catch {
    return tz;
  }
}

function inZone(iso: string, tz: string, options: Intl.DateTimeFormatOptions): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  try {
    return date.toLocaleString("en-US", { timeZone: tz, ...options });
  } catch {
    return date.toLocaleString(undefined, options);
  }
}

export function formatTimeInZone(iso: string | null | undefined, tz: string): string {
  if (!iso) return "—";
  return inZone(iso, tz, { hour: "numeric", minute: "2-digit" });
}

export function formatDateInZone(iso: string | null | undefined, tz: string): string {
  if (!iso) return "—";
  return inZone(iso, tz, { weekday: "short", month: "short", day: "numeric" });
}

export function formatDateTimeInZone(iso: string | null | undefined, tz: string): string {
  if (!iso) return "—";
  return inZone(iso, tz, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

/** Compact slot range for narrow columns: "8–10 AM", "11 AM–1 PM", "9:30–11 AM". */
export function formatSlotRange(startIso: string, endIso: string, tz: string): string {
  const parts = (iso: string) => {
    const text = new Date(iso).toLocaleTimeString("en-US", {
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
      timeZone: tz,
    });
    const match = text.match(/(\d+):(\d+)\s*(AM|PM)/i);
    if (!match) return { label: text, meridiem: "" };
    const [, hour, minute, meridiem] = match;
    return { label: `${hour}${minute === "00" ? "" : `:${minute}`}`, meridiem };
  };
  const start = parts(startIso);
  const end = parts(endIso);
  const sameMeridiem = start.meridiem === end.meridiem;
  return `${start.label}${sameMeridiem ? "" : ` ${start.meridiem}`}–${end.label} ${end.meridiem}`;
}

export function localToday(tz: string): string {
  return localDateOf(new Date().toISOString(), tz);
}

export function localDateOf(iso: string | Date, tz: string): string {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date(iso));
    const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
    return `${get("year")}-${get("month")}-${get("day")}`;
  } catch {
    return new Date(iso).toISOString().slice(0, 10);
  }
}

export function localHour(iso: string, tz: string): number {
  try {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: tz, hour: "numeric", hour12: false }).formatToParts(
      new Date(iso),
    );
    const value = Number(parts.find((p) => p.type === "hour")?.value ?? 0);
    return value === 24 ? 0 : value;
  } catch {
    return new Date(iso).getHours();
  }
}

/** "Thu, Sep 18" from a YYYY-MM-DD business-local date. */
export function formatLocalDate(localDate: string): string {
  const parsed = new Date(`${localDate}T12:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return localDate;
  return parsed.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
}

export function relativeTime(iso?: string | null): string {
  if (!iso) return "—";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "—";
  const diff = Date.now() - then;
  if (diff < 60_000) return "just now";
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`;
  if (diff < 172_800_000) return "yesterday";
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

// --- Operational language -----------------------------------------------------

export const OUTCOME_LABELS: Record<string, string> = {
  appointment_booked: "Appointment booked",
  information_only: "Information only",
  unsupported_service_area: "Outside service area",
  no_available_slot: "No open times",
  caller_disconnected: "Caller hung up",
  booking_failed: "Could not book",
  safety_redirect: "Safety redirect",
  unknown: "Processing",
};

export function outcomeLabel(outcome?: string | null): string {
  return OUTCOME_LABELS[outcome ?? ""] ?? "Processing";
}

export const APPOINTMENT_STATUS_LABELS: Record<string, string> = {
  confirmed: "Confirmed",
  completed: "Completed",
  cancelled: "Cancelled",
  no_show: "No-show",
};

export function formatPhone(phone?: string | null): string {
  if (!phone) return "Unknown caller";
  const digits = phone.replace(/\D/g, "");
  if (digits.length === 11 && digits.startsWith("1")) {
    return `(${digits.slice(1, 4)}) ${digits.slice(4, 7)}-${digits.slice(7)}`;
  }
  if (digits.length === 10) {
    return `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`;
  }
  return phone;
}

/** Add days to an ISO date (YYYY-MM-DD), UTC-safe. */
export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Monday of the week containing an ISO date (YYYY-MM-DD). */
export function mondayOf(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  const dow = (d.getUTCDay() + 6) % 7; // Monday = 0
  d.setUTCDate(d.getUTCDate() - dow);
  return d.toISOString().slice(0, 10);
}
