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

export type Business = {
  id: string;
  name: string;
  slug: string;
  timezone: string;
  phone?: string;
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

export type Slot = {
  id: string;
  start_at: string;
  end_at: string;
  capacity: number;
  booked_count: number;
  remaining: number;
  enabled: boolean;
  label?: string;
};

export type Customer = {
  id: string;
  name: string;
  phone: string;
  address?: { street?: string; city?: string; state?: string; zip?: string };
  created_at: string;
  last_appointment_at?: string;
};

export type Appointment = {
  id: string;
  customer_id: string;
  service_id: string;
  service_slug: string;
  slot_id: string;
  start_at: string;
  end_at: string;
  status: "confirmed" | "cancelled" | "completed" | "no_show";
  source: string;
  label?: string;
  created_at: string;
};

export type Call = {
  id: string;
  vapi_call_id: string;
  caller_phone?: string;
  started_at?: string;
  ended_at?: string;
  duration_seconds?: number;
  intent?: string;
  outcome?: string;
  summary?: string;
  summary_status?: string;
  transcript?: string;
  messages?: { role: string; message?: string; content?: string; time?: number }[];
  appointment_id?: string;
  ended_reason?: string;
};

export type CallDetail = {
  call: Call;
  appointment: Appointment | null;
  derived_outcome: string;
};

export type Summary = {
  date: string;
  timezone: string;
  calls_today: number;
  appointments_booked_today: number;
  new_customers_today: number;
  booking_rate: number;
  upcoming_appointments: Appointment[];
};

export type ActivityItem = {
  type: "call" | "appointment";
  id: string;
  at: string;
  label: string;
  detail: string;
};

export type Paged<T> = { next_cursor: string | null } & T;
