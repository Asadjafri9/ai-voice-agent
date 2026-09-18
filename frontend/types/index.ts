export type ApiError = {
  code: string;
  message: string;
  retryable: boolean;
  request_id?: string;
};

export type Session = {
  email: string;
  business_id: string;
  business_name: string;
  role: string;
};

export type Address = {
  street?: string;
  city?: string;
  state?: string;
  zip_code?: string;
  zip?: string; // legacy field name, normalized away
};

export type Business = {
  id: string;
  name: string;
  slug: string;
  timezone: string;
  phone?: string;
  email?: string;
  address?: { city?: string; state?: string };
  working_hours?: Record<string, { open: string; close: string } | null>;
  service_zip_codes: string[];
  ai_settings?: { assistant_name?: string; greeting?: string; transcript_retention_days?: number };
  voice?: { vapi_assistant_id?: string; vapi_phone_number_id?: string; sync_status?: string };
  faq?: string[];
  active: boolean;
};

export type Service = {
  id: string;
  name: string;
  slug: string;
  description: string;
  duration_minutes: number;
  active: boolean;
};

export type SlotState = "open" | "full" | "closed";

export type Slot = {
  id: string;
  start_at: string;
  end_at: string;
  local_date?: string;
  capacity: number;
  booked_count: number;
  remaining: number;
  enabled: boolean;
  state?: SlotState;
  label?: string;
};

export type AvailabilityHealth = {
  next_open: { slot_id: string; start_at: string; end_at: string; label: string; remaining: number } | null;
  open_slots_7d: number;
  days_without_availability: string[];
  business_days_covered: number;
  business_days_total: number;
  low_coverage: boolean;
};

export type AvailabilityResponse = {
  slots: Slot[];
  timezone: string;
  health: AvailabilityHealth;
};

export type RepeatingPreview = {
  create: { start_at: string; end_at: string; local_date: string; label: string; capacity: number }[];
  skipped: { start_at: string; label: string; reason: "past" | "exists" }[];
  conflicts: { start_at: string; label: string; reason: "overlap" }[];
};

export type Customer = {
  id: string;
  name: string;
  phone: string;
  address?: Address;
  created_at: string;
  last_appointment_at?: string;
};

export type AppointmentStatus = "confirmed" | "cancelled" | "completed" | "no_show";

export type StatusHistoryEntry = { status: string; at: string; actor?: string };

export type Appointment = {
  id: string;
  customer_id: string;
  service_id?: string;
  service_slug: string;
  service_name?: string;
  slot_id?: string;
  start_at: string;
  end_at: string;
  local_date?: string;
  status: AppointmentStatus;
  status_at?: string | null;
  issue?: string;
  customer_name?: string;
  customer_phone?: string;
  service_address?: Address;
  source: string;
  source_label?: string;
  vapi_call_id?: string;
  label?: string;
  created_at: string;
  status_history?: StatusHistoryEntry[];
};

export type AppointmentScope = "today" | "upcoming" | "past" | "cancelled" | "all";

export type AppointmentsResponse = {
  appointments: Appointment[];
  next_cursor: string | null;
  counts: Record<AppointmentScope, number>;
  timezone: string;
};

export type Call = {
  id: string;
  vapi_call_id: string;
  caller_phone?: string;
  caller_label?: string;
  call_type?: string;
  started_at?: string;
  ended_at?: string;
  created_at?: string;
  duration_seconds?: number;
  status?: string;
  intent?: string;
  outcome?: string;
  outcome_label?: string;
  summary?: string;
  summary_status?: string;
  transcript?: string;
  messages?: { role: string; message?: string; content?: string; time?: number }[];
  appointment_id?: string;
  customer_id?: string;
  ended_reason?: string;
  final_pending?: boolean;
  delayed?: boolean;
  state?: "in_call" | "finishing" | "ready" | "needs_review";
};

export type CallDetail = {
  call: Call;
  appointment: Appointment | null;
  derived_outcome: string;
  timezone?: string;
};

export type CallsResponse = { calls: Call[]; next_cursor: string | null; timezone?: string };

export type AttentionItem = {
  type: string;
  count: number;
  message: string;
  href: string;
};

export type OverviewMetrics = {
  calls_answered: number;
  calls_completed: number;
  appointments_booked: number;
  booking_numerator: number;
  booking_denominator: number;
  booking_rate: number;
  visits_completed: number;
};

export type TrendDay = {
  date: string;
  weekday: string;
  calls_answered: number;
  appointments_booked: number;
  booking_rate: number;
};

export type RecentCallRow = {
  id: string;
  caller_name?: string;
  caller_phone?: string;
  at?: string;
  outcome: string;
  outcome_label: string;
  duration_seconds?: number;
  appointment_id?: string;
  processing: boolean;
  delayed: boolean;
  state?: "in_call" | "finishing" | "ready" | "needs_review";
};

export type Overview = {
  meta: {
    timezone: string;
    local_date: string;
    generated_at: string;
    trend_days: number;
    period: "today" | "7d" | "30d";
    period_from: string;
    period_to: string;
  };
  metrics: OverviewMetrics;
  trend: TrendDay[];
  attention: AttentionItem[];
  schedule: { today: Appointment[]; next: Appointment[] };
  recent_calls: RecentCallRow[];
  availability_health: AvailabilityHealth;
};

export type Paged<T> = { next_cursor: string | null } & T;
