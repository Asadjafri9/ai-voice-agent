# HVAC AI Voice Receptionist MVP — Reviewed Implementation Plan

- Status: implementation-ready
- Version: 2.1
- Reviewed: 2026-09-17
- Target: polished single-business sales demo with a clean path to multi-tenancy

## 1. Purpose

Build one reliable vertical workflow:

> Inbound phone call → natural AI conversation → qualified HVAC request → confirmed appointment → visible call and appointment in the admin dashboard.

The MVP is successful only when a real caller can complete that workflow without a human and the resulting data appears in the dashboard within 10 seconds of the relevant backend event.

This document supersedes the original PRD where they conflict. The original product direction is sound; the changes below close correctness, safety, security, concurrency, and deployment gaps.

## 2. Important Corrections to the Original PRD

1. **A minimal safety escape is mandatory.** Full emergency dispatch remains out of scope, but the assistant must recognize obvious danger statements such as fire, smoke, gas odor, a carbon-monoxide alarm, sparks, or a person in immediate danger. It must stop normal booking, state that it cannot handle emergencies, tell the caller to leave the area if appropriate and contact 911 or the relevant utility emergency line, and avoid diagnosis. Ignoring emergency language is not acceptable.
2. **Booking must be atomic.** Reading availability and later incrementing `booked` can overbook when two calls select the same last slot. Booking must use a MongoDB transaction plus a conditional slot increment and unique idempotency index.
3. **Trusted identifiers must not come from the model.** `business_id`, Vapi call ID, assistant ID, and called phone-number ID must be derived from the authenticated Vapi request envelope. They are not tool arguments the model can invent.
4. **Use one Vapi integration contract.** Custom function tools send a `tool-calls` server message and expect a `results` response. A single authenticated endpoint will parse tool calls and call lifecycle events instead of mixing webhook and ordinary REST assumptions.
5. **Use current Vapi structured outputs.** Configure a post-call structured output for summary and extracted call metadata. Business outcomes such as `appointment_booked` remain backend-derived, not trusted from AI analysis.
6. **Polling is the MVP realtime mechanism.** Cross-origin SSE with session-cookie authentication adds avoidable reconnect complexity. Poll the dashboard every 5 seconds. Add SSE only after the complete demo flow is stable.
7. **Store appointment times as timezone-aware instants.** Do not use separate date and time strings as the source of truth. Store UTC `start_at` and `end_at`, retain the business IANA timezone, and format in that timezone.
8. **Tenant authorization must be explicit.** Every admin request resolves the signed-in demo admin to a business on the backend. The browser never chooses a trusted `business_id`.
9. **Call-data privacy needs a product policy.** Audio recording is disabled by default. The greeting discloses that the caller is speaking with an AI and that the call may be transcribed for scheduling and quality. Transcript retention is limited and configurable. Final wording and retention must be reviewed for the jurisdictions in which the demo is used.
10. **Demo infrastructure cannot sleep.** The voice tool backend must be on an always-on Render instance. A sleeping free service can make live tool calls time out and ruin the demo.

## 3. Product Scope

### 3.1 Supported caller intents

- AC repair
- Heating repair
- HVAC maintenance/tune-up
- Replacement or installation estimate
- General business questions

### 3.2 Required booking information

- Customer name
- Reachable phone number
- Service address
- Five-digit service ZIP code
- Supported service
- Short issue or requirement description
- Selected appointment slot
- Explicit verbal confirmation immediately before booking

Email is optional. Caller ID may supply the phone number when present; if it is unavailable or withheld, the assistant asks for a callback number and repeats it for confirmation.

### 3.3 Explicit non-goals

- HVAC diagnosis or troubleshooting instructions
- Pricing, quotes, invoices, or payment collection
- Emergency dispatch or human transfer
- Technician assignment, routing, or GPS
- CRM, calendar, or field-service integrations
- Rescheduling or cancellation by phone
- Outbound calling or lead nurturing
- Multiple branches, languages, or complex roles
- Mobile application or customer portal
- Audio recording in the default MVP configuration

### 3.4 Default demo business

- Name: CoolAir Heating & Cooling
- Assistant name: Emily
- Market: residential HVAC in Dallas, Texas
- Timezone: `America/Chicago`
- Hours: Monday–Friday 8:00 AM–6:00 PM; Saturday 9:00 AM–3:00 PM; Sunday closed
- ZIP codes: `75201`, `75202`, `75203`, `75204`, `75001`, `75006`
- Services: AC Repair, Heating Repair, HVAC Maintenance, Replacement Estimate
- Slot duration: two hours
- Default slot capacity: one
- Availability horizon: next 14 business days
- Maximum appointments created per call: one

All business facts are stored in MongoDB. No business fact should be duplicated across route code, UI components, and prompts.

## 4. Caller Experience and Guardrails

### 4.1 Greeting

Use a brief disclosure:

> Thanks for calling CoolAir Heating & Cooling. I’m Emily, the AI receptionist. This call may be transcribed for scheduling and quality. How can I help you today?

The final consent wording must be approved before production use. If audio recording is later enabled, configure an appropriate recording-consent flow and do not rely on the transcript disclosure alone.

### 4.2 Conversation rules

The assistant must:

- Ask one important question at a time.
- Keep spoken responses short and natural.
- Confirm names, addresses, phone numbers, exact dates, and time windows.
- Use tools for business facts, service-area checks, availability, and booking.
- Never invent availability, pricing, service coverage, or booking success.
- Never say an appointment is confirmed until `book_appointment` returns success.
- Never diagnose equipment or provide repair instructions.
- Re-query availability whenever the caller changes the date or time.
- Treat the most recently confirmed value as current when a caller corrects information.
- Interpret and speak dates in the business timezone.
- Repeat an exact calendar date when the caller says “today,” “tomorrow,” or a weekday.
- Offer at most three slots at a time.
- On tool failure, apologize, state that booking could not be completed, and avoid claiming success.
- On an unsupported request, explain the supported services without pretending the business can help.

### 4.3 Safety escape

If the caller mentions fire, smoke, a gas smell, a carbon-monoxide alarm, sparks, active electrical burning, or immediate danger:

1. Stop the booking flow.
2. Do not troubleshoot or diagnose.
3. State that the AI cannot handle emergencies.
4. Tell the caller to move to a safe location if needed and contact 911 or the relevant utility emergency line.
5. Do not create an appointment during that call.
6. Save the call outcome as `safety_redirect`.

This is a narrow safety guardrail, not an emergency dispatch feature.

### 4.4 Successful booking flow

1. Identify one supported intent.
2. Ask for and validate the service ZIP code.
3. Stop if the area is unsupported.
4. Collect name, service address, phone if needed, and a brief description.
5. Ask for a preferred date.
6. Retrieve real slots.
7. Offer up to three slots in local time.
8. Record the caller’s selection in conversation state only; do not reserve yet.
9. Read back customer, service, address, exact date, time window, and issue.
10. Ask for explicit confirmation.
11. Call `book_appointment` once confirmed.
12. If booking succeeds, read back the confirmation.
13. If the slot was taken, retrieve fresh slots and offer alternatives.

## 5. Architecture

```text
Caller
  ↓
Vapi phone number + saved assistant
  ↓ authenticated server messages
FastAPI /api/v1/integrations/vapi/server
  ├─ tool dispatcher
  ├─ booking service
  ├─ call-event processor
  └─ business/service lookup
  ↓
MongoDB Atlas
  ↑
FastAPI authenticated admin API
  ↑ demo admin session cookie
Next.js admin dashboard on Vercel
```

### 5.1 Technology choices

Frontend:

- Next.js App Router
- TypeScript with strict mode
- Tailwind CSS
- shadcn/ui
- Lucide icons
- Recharts only for the small overview trend chart

Backend:

- Python 3.12+
- FastAPI
- Pydantic v2
- Current PyMongo async API using a shared `AsyncMongoClient`
- `httpx` for Vapi API calls
- Uvicorn

Infrastructure:

- Vercel for frontend
- Always-on Render web service for backend
- MongoDB Atlas replica-set cluster; Free is acceptable for development/demo, but it has no managed backups and should not be treated as production storage
- Vapi for telephony, orchestration, transcription, model, voice, tools, and end-of-call artifacts

### 5.2 Key architecture decisions

- The backend owns all authorization, tenant scoping, validation, booking, and derived outcomes.
- Vapi never connects to MongoDB.
- The frontend never calls Vapi or MongoDB directly.
- Demo authentication is implemented in FastAPI and MongoDB; no external auth provider is required.
- A saved Vapi assistant and saved tool/server configuration are used so Vapi credentials are attached consistently.
- General business facts are read through tools at call time.
- Assistant name and first-message changes are synchronized to the saved Vapi assistant through the backend.
- Dashboard data refreshes every 5 seconds while visible and after each admin mutation.

## 6. Tenant and Identity Model

Even with one demo company, all records carry `business_id`.

### 6.1 Admin identity

Use one seeded demo admin account stored in MongoDB. This is intentionally small and is not intended to be production-grade identity management.

1. `POST /api/v1/auth/login` accepts email and password.
2. FastAPI looks up the normalized email in `admin_users`.
3. FastAPI verifies the Argon2id password hash.
4. FastAPI creates a random opaque session token, stores only its hash in MongoDB, and sets the token in an HTTP-only cookie.
5. Protected requests hash the cookie token, look up an unexpired/non-revoked session, resolve the admin’s `business_id`, and apply that tenant filter.
6. `POST /api/v1/auth/logout` invalidates the session and clears the cookie.

Use `SameSite=Lax`, `Secure` in production, and exact CORS credentials configuration. If Vercel and Render remain on unrelated domains in production, route browser API calls through a same-origin Next.js proxy or use a shared custom parent domain so the cookie is reliable.

Do not store plaintext passwords. Do not accept an admin-provided `business_id` as authorization.

### 6.2 Voice tenant resolution

For each Vapi request, resolve the business from trusted call metadata in this order:

1. Vapi phone-number ID mapped in `businesses.voice.vapi_phone_number_id`.
2. Saved assistant ID mapped in `businesses.voice.vapi_assistant_id`.
3. Reject the request if neither maps to exactly one active business.

The model-facing tool schemas must not contain `business_id`, `vapi_call_id`, assistant ID, or phone-number ID.

## 7. Vapi Integration

### 7.1 Server endpoint

Use one endpoint:

```text
POST /api/v1/integrations/vapi/server
```

It handles:

- `tool-calls`
- `status-update`
- `end-of-call-report`

Only `tool-calls` requires a synchronous tool result. Informational events return a fast `2xx` after an idempotent upsert.

### 7.2 Authentication

- Configure a saved Vapi HMAC credential on the assistant/server and every custom tool.
- Verify the signature against the raw request body.
- Verify the timestamp header and reject stale requests to reduce replay risk.
- Use constant-time signature comparison.
- Reject unknown or missing authentication before parsing tool arguments.
- Never expose the Vapi private API key to callers or the frontend.

### 7.3 Tool response contract

For `tool-calls`, return the provider’s expected shape:

```json
{
  "results": [
    {
      "toolCallId": "tool-call-id-from-request",
      "result": {
        "success": true
      }
    }
  ]
}
```

Each result must use the incoming tool-call ID. Unknown tools return a safe structured failure and are logged.

### 7.4 Required tools

#### `get_business_info`

No model-generated parameters.

Returns:

- Name, city, state, timezone
- Current local date and time
- Today’s hours and weekly hours
- Active service names and descriptions
- Service ZIP codes only when directly asked; do not read a long list aloud
- Assistant-safe FAQ facts

#### `check_service_area`

Input:

```json
{ "zip_code": "75201" }
```

Rules:

- Normalize spaces and punctuation.
- Require exactly five digits for the MVP.
- Compare exact strings; do not use numeric ranges.
- Return `INVALID_ZIP_CODE` or `OUTSIDE_SERVICE_AREA` distinctly.

#### `get_available_slots`

Input:

```json
{
  "service_slug": "ac_repair",
  "preferred_date": "2026-09-18"
}
```

Rules:

- Validate active service.
- Interpret date in the business timezone.
- Reject past dates.
- Return only enabled future slots where `booked_count < capacity`.
- Return at most the first five slots; the assistant speaks no more than three.
- Return ISO timestamps plus human-readable local labels.

#### `book_appointment`

Model-generated input:

```json
{
  "customer_name": "John Smith",
  "phone": "+12145551234",
  "street_address": "123 Main Street",
  "city": "Dallas",
  "state": "TX",
  "zip_code": "75201",
  "service_slug": "ac_repair",
  "issue": "AC is running but blowing warm air",
  "slot_id": "slot_opaque_id",
  "customer_confirmed": true
}
```

Rules:

- `slot_id` must come from a prior availability result for the same business.
- The backend derives the Vapi call ID and business ID from the request.
- `customer_confirmed` is necessary but not sufficient; all backend checks still run.
- Return the existing appointment on an idempotent retry.
- Never expose raw database errors.

### 7.5 Post-call data

Configure a Vapi structured output attached through the assistant artifact plan with:

- Concise two-to-three sentence summary
- Primary intent
- Caller name if known
- Service ZIP if known
- Issue description
- Whether the caller requested a booking

Treat these fields as AI-generated display aids. Derive authoritative `outcome`, `appointment_id`, customer relationship, and booking status from backend records.

On `end-of-call-report`, upsert:

- Vapi call ID
- Caller phone
- Start/end timestamps and duration
- Transcript and message list
- Structured output summary when present
- Ended reason
- Related customer and appointment
- Backend-derived outcome

If the summary is not yet present, store `summary_status: pending`; the call detail endpoint may perform one idempotent Vapi reconciliation fetch and then cache the result.

## 8. Data Model

Use UTC timestamps for storage and ISO 8601 serialization. Include `created_at` and `updated_at` on mutable records.

### 8.1 `businesses`

```json
{
  "_id": "...",
  "name": "CoolAir Heating & Cooling",
  "slug": "coolair",
  "timezone": "America/Chicago",
  "phone": "+1...",
  "address": { "city": "Dallas", "state": "TX" },
  "working_hours": {},
  "service_zip_codes": ["75201", "75202"],
  "ai_settings": {
    "assistant_name": "Emily",
    "greeting": "...",
    "transcript_retention_days": 30
  },
  "voice": {
    "vapi_assistant_id": "...",
    "vapi_phone_number_id": "...",
    "sync_status": "synced"
  },
  "active": true
}
```

### 8.2 `admin_users`

```json
{
  "_id": "...",
  "email": "owner@example.com",
  "password_hash": "argon2id$...",
  "business_id": "...",
  "role": "admin",
  "active": true
}
```

Unique index: `email`.

For this demo, seed exactly one admin user. The data model keeps `business_id` on the user so a later multi-business implementation can replace this with a real membership model.

### 8.3 `sessions`

```json
{
  "_id": "...",
  "admin_user_id": "...",
  "token_hash": "sha256...",
  "created_at": "...",
  "expires_at": "...",
  "revoked_at": null
}
```

Unique index: `token_hash`. TTL index: `expires_at`.

The browser receives only the opaque token in the HTTP-only cookie. A logout marks the session revoked and clears the cookie.

### 8.4 `services`

```json
{
  "_id": "...",
  "business_id": "...",
  "name": "AC Repair",
  "slug": "ac_repair",
  "description": "Residential air conditioning repair",
  "duration_minutes": 120,
  "active": true
}
```

Unique index: `(business_id, slug)`.

### 8.5 `availability_slots`

Use one document per slot instead of a date document with an embedded slot array.

```json
{
  "_id": "...",
  "business_id": "...",
  "start_at": "2026-09-18T15:00:00Z",
  "end_at": "2026-09-18T17:00:00Z",
  "capacity": 1,
  "booked_count": 0,
  "enabled": true
}
```

Indexes:

- Unique `(business_id, start_at, end_at)`
- `(business_id, start_at, enabled)`

Rules:

- `capacity >= 1`
- `0 <= booked_count <= capacity`
- Do not disable, delete, or reduce a slot below its booked count.

### 8.6 `customers`

```json
{
  "_id": "...",
  "business_id": "...",
  "name": "John Smith",
  "phone": "+12145551234",
  "email": null,
  "address": {
    "street": "123 Main Street",
    "city": "Dallas",
    "state": "TX",
    "zip_code": "75201"
  }
}
```

Unique index: `(business_id, phone)` when phone is present and normalized.

### 8.7 `appointments`

```json
{
  "_id": "...",
  "business_id": "...",
  "customer_id": "...",
  "service_id": "...",
  "service_slug": "ac_repair",
  "slot_id": "...",
  "start_at": "2026-09-18T15:00:00Z",
  "end_at": "2026-09-18T17:00:00Z",
  "service_address": {
    "street": "123 Main Street",
    "city": "Dallas",
    "state": "TX",
    "zip_code": "75201"
  },
  "issue": "AC is running but blowing warm air",
  "status": "confirmed",
  "source": "ai_phone",
  "vapi_call_id": "call_123"
}
```

Indexes:

- Unique partial index `(business_id, vapi_call_id)` for AI-phone appointments
- `(business_id, start_at, status)`
- `(business_id, customer_id, created_at)`

The appointment stores an address snapshot so later customer edits do not change historical jobs.

### 8.8 `calls`

```json
{
  "_id": "...",
  "business_id": "...",
  "vapi_call_id": "call_123",
  "customer_id": "...",
  "caller_phone": "+12145551234",
  "started_at": "...",
  "ended_at": "...",
  "duration_seconds": 183,
  "intent": "ac_repair",
  "outcome": "appointment_booked",
  "summary": "...",
  "summary_status": "ready",
  "transcript": "...",
  "messages": [],
  "appointment_id": "...",
  "ended_reason": "customer-ended-call"
}
```

Unique index: `(business_id, vapi_call_id)`.

Allowed outcomes:

- `appointment_booked`
- `information_only`
- `unsupported_service_area`
- `no_available_slot`
- `caller_disconnected`
- `booking_failed`
- `safety_redirect`
- `unknown`

### 8.9 `integration_events`

Store a short-lived deduplication record for processed lifecycle messages:

```json
{
  "provider": "vapi",
  "business_id": "...",
  "call_id": "...",
  "message_type": "end-of-call-report",
  "fingerprint": "sha256-of-stable-fields",
  "processed_at": "...",
  "expires_at": "..."
}
```

Use a unique index on `fingerprint` and a TTL index on `expires_at`.

## 9. Booking Consistency and Idempotency

Execute booking in a short MongoDB transaction:

1. Resolve trusted `business_id` and `vapi_call_id`.
2. If an appointment already exists for that business and call, return it as an idempotent success.
3. Validate confirmation, service, ZIP, normalized phone, address, and slot ownership.
4. Verify the slot is enabled, in the future, and compatible with the service duration.
5. Conditionally update the slot using a filter equivalent to `booked_count < capacity` and increment `booked_count` by one.
6. If no slot matched, abort and return `SLOT_UNAVAILABLE`.
7. Upsert or update the customer under the unique business/phone index.
8. Insert the appointment under the unique business/call index.
9. Commit.

If any operation fails, the transaction aborts, including the slot increment.

Cancellation from the admin dashboard must also be transactional:

1. Change only a currently `confirmed` appointment to `cancelled`.
2. Decrement the related slot exactly once.
3. Never allow the counter below zero.

Completion does not return capacity.

## 10. Backend API

Prefix all routes with `/api/v1`.

### 10.1 Public operational endpoints

```text
GET  /health/live
GET  /health/ready
POST /integrations/vapi/server
```

`/health/ready` checks configuration and a bounded database ping without exposing secrets.

### 10.2 Authenticated admin endpoints

```text
POST  /auth/login
POST  /auth/logout
GET   /auth/me

GET   /business
PATCH /business
PATCH /business/voice

GET   /services
POST  /services
PATCH /services/{service_id}

GET   /availability?from=&to=
POST  /availability
PATCH /availability/{slot_id}

GET   /customers?cursor=&search=
GET   /customers/{customer_id}

GET   /appointments?cursor=&from=&to=&status=
GET   /appointments/{appointment_id}
PATCH /appointments/{appointment_id}/status

GET   /calls?cursor=&outcome=
GET   /calls/{call_id}

GET   /dashboard/summary?date=
GET   /dashboard/activity?cursor=
```

Requirements:

- Cursor pagination for calls, customers, and appointments.
- Maximum page size of 100; default 25.
- Consistent structured error envelope.
- Pydantic validation for path, query, and body input.
- Tenant filter added in the service/repository layer, not repeated ad hoc in routes.
- No raw MongoDB IDs or exceptions in spoken tool errors.

### 10.3 Error envelope

```json
{
  "success": false,
  "error": {
    "code": "SLOT_UNAVAILABLE",
    "message": "That appointment time is no longer available.",
    "retryable": true,
    "request_id": "req_..."
  }
}
```

## 11. Authentication and Security

- Protect dashboard routes with a frontend auth check for user experience.
- Enforce the actual session check in FastAPI on every protected endpoint.
- Hash passwords with Argon2id and compare hashes using the password library’s constant-time verifier.
- Rate-limit login attempts by IP and normalized email.
- Return the same generic error for unknown email and wrong password.
- Use a short-lived opaque HTTP-only session cookie backed by the `sessions` collection, and invalidate it on logout.
- Never log passwords, session tokens, or full login payloads.
- Allow CORS only from explicit frontend origins.
- Authenticate Vapi separately with HMAC; demo admin auth is not used for provider webhooks.
- Apply request body size limits.
- Apply basic rate limits to Vapi and admin endpoints.
- Normalize phone numbers to E.164 when possible.
- Escape transcript content in the UI; never render it as HTML.
- Redact phone, address, transcript, tokens, and secrets from normal logs.
- Store secrets only in platform environment settings.
- Use separate credentials for development and production.
- Rotate the session-signing and Vapi secrets after any accidental exposure.
- Add dependency and secret scanning in CI.

### 11.1 Data retention

- Audio recording: disabled by default.
- Transcripts/messages: default 30-day retention for the demo.
- Integration dedupe events: seven-day TTL.
- Appointments/customers: retained until manually removed for the demo.
- Add an admin-only development reset script for seeded/demo records; never expose it as a public endpoint.

## 12. Admin Dashboard

### 12.1 Required routes

```text
/dashboard
/dashboard/calls
/dashboard/calls/[id]
/dashboard/appointments
/dashboard/customers
/dashboard/customers/[id]
/dashboard/services
/dashboard/availability
/dashboard/settings
```

### 12.2 MVP page priority

Tier 1 — required for the sales demo:

- Overview
- Calls list and call detail
- Appointments list and detail
- Availability
- Settings

Tier 2 — complete after the vertical flow works:

- Customers
- Services management
- Optional overview chart

### 12.3 Overview definitions

- **Calls Today:** calls whose `started_at` falls within today in the business timezone.
- **Appointments Booked:** confirmed appointments created today, not appointments scheduled for today.
- **New Customers:** customers created today.
- **Booking Rate:** calls with outcome `appointment_booked` divided by completed inbound calls eligible for booking. Exclude calls still in progress and known spam/test health calls.

### 12.4 Refresh behavior

- Poll summary, calls, and appointments every 5 seconds while the browser tab is visible.
- Pause polling while hidden.
- Refresh immediately after admin mutations.
- Show `Last updated` and a non-blocking degraded-state banner after repeated failures.
- Do not implement SSE until after MVP acceptance tests pass.

### 12.5 UI states

Every page must have:

- Loading skeleton
- Empty state
- Error state with retry
- Success/error toast for mutations
- Accessible labels and keyboard navigation
- Responsive behavior down to tablet width
- Consistent status badges

Never show developer concepts such as token counts or tool payloads in the main product UI.

## 13. Business Settings and Vapi Synchronization

Business hours, services, service ZIPs, and FAQ facts are read dynamically from MongoDB through tools.

Assistant name and greeting affect Vapi’s saved assistant configuration. The backend must:

1. Validate the requested values.
2. Patch the saved Vapi assistant with the private API key.
3. Persist the accepted values and `voice.sync_status: synced`.
4. On failure, return a clear admin error and set `voice.sync_status: error` for retry.

Do not silently show a greeting in Settings that the live assistant is not using.

## 14. Environment Configuration

Backend `.env.example`:

```env
APP_ENV=development
API_BASE_URL=http://localhost:8000
FRONTEND_ORIGINS=http://localhost:3000

MONGODB_URI=
MONGODB_DATABASE=ai_voice_agent

AUTH_SESSION_SECRET=
AUTH_COOKIE_NAME=ai_voice_session
AUTH_SESSION_TTL_HOURS=24
DEMO_ADMIN_EMAIL=owner@example.com
DEMO_ADMIN_PASSWORD=

VAPI_API_KEY=
VAPI_HMAC_SECRET=
VAPI_SIGNATURE_HEADER=x-vapi-signature
VAPI_TIMESTAMP_HEADER=x-vapi-timestamp
VAPI_MAX_TIMESTAMP_SKEW_SECONDS=300

LOG_LEVEL=INFO
TRANSCRIPT_RETENTION_DAYS=30
```

Frontend `.env.example`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

The exact HMAC header names and payload format must match the credential configured in Vapi. `DEMO_ADMIN_PASSWORD` is used only by the idempotent seed command to create the hashed database record; it must never be returned by an API or committed to Git.

## 15. Repository Layout

```text
ai-voice-agent/
├── frontend/
│   ├── app/
│   ├── components/
│   ├── hooks/
│   ├── lib/
│   ├── types/
│   ├── public/
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── auth/
│   │   ├── core/
│   │   ├── db/
│   │   ├── integrations/vapi/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   ├── scripts/
│   ├── tests/
│   ├── pyproject.toml
│   └── render.yaml
├── plan/
├── docs/
├── docker-compose.yml
├── .github/workflows/
├── .gitignore
└── README.md
```

Route handlers validate and translate HTTP. Business rules live in services. MongoDB queries live in repositories. Vapi-specific parsing stays in `integrations/vapi`.

## 16. Seed Data

Provide an idempotent seed command that:

- Creates or updates the CoolAir business.
- Creates the four services.
- Creates the configured ZIP list and business hours.
- Generates slots for the next 14 business days in `America/Chicago`.
- Skips closed days.
- Handles daylight-saving transitions through timezone-aware datetime conversion.
- Optionally creates clearly marked demo calls, customers, and appointments.
- Never overwrites real records created by live calls.

The seed command must be safe to run repeatedly.

## 17. Observability and Reliability

### 17.1 Structured logs

Include:

- Timestamp
- Environment
- Request/correlation ID
- Route and status
- Latency
- Vapi call ID when applicable
- Tool name
- Appointment ID on success
- Stable error code

Do not log full request bodies for Vapi tools or transcripts.

### 17.2 Performance targets

- Normal tool-call p95: under 2 seconds
- Normal admin API p95: under 500 ms excluding cold local development
- Vapi webhook acknowledgement: under 1 second for informational events
- Dashboard visibility: within 10 seconds
- Demo backend availability: always-on during demos

### 17.3 Failure behavior

- Database unavailable: tool returns a retryable service failure; assistant does not claim booking.
- Vapi retry/duplicate: event upsert and appointment booking are idempotent.
- Out-of-order lifecycle events: call upsert merges non-null fields and never erases final data with an earlier status.
- Summary unavailable: call remains visible with `Summary processing`.
- Slot race: exactly one booking succeeds when one place remains.

## 18. Testing Strategy

### 18.1 Backend unit tests

- ZIP normalization and exact service-area matching
- Service validation
- Timezone and daylight-saving conversion
- Availability filtering
- Required booking fields
- Unsupported ZIP rejection
- Past/disabled/full slot rejection
- Existing appointment idempotent return
- Call outcome derivation
- Login, logout, session expiry, password hashing, and admin-to-business resolution
- Vapi signature and replay validation

### 18.2 Integration tests with MongoDB

- Successful transaction creates customer and appointment and increments slot
- Failed insert rolls back slot increment
- Two concurrent callers compete for one-capacity slot; one succeeds
- Duplicate tool delivery creates one appointment
- Cancellation decrements capacity once
- Duplicate cancellation does not decrement twice
- Cross-business reads and writes are rejected
- Duplicate/end-of-order Vapi events produce one call record

Use a replica-set-capable MongoDB test environment because standalone MongoDB does not exercise transaction behavior correctly.

### 18.3 API tests

- Unauthenticated admin request → `401`
- Authenticated session without an active admin record → `403`
- Spoofed/unsigned Vapi request → `401`
- Stale signed Vapi request → `401`
- Invalid model arguments → structured tool failure
- Pagination and tenant filters
- CORS allowed and rejected origins

### 18.4 Frontend tests

- Authenticated route guard
- Overview metric formatting
- Calls and appointments states
- Transcript rendering as text
- Availability form validation
- Settings Vapi-sync error state
- Polling pauses/resumes with document visibility

### 18.5 Manual voice acceptance scenarios

1. AC repair booking
2. Maintenance booking
3. Replacement estimate without invented pricing
4. Saturday hours FAQ
5. Unsupported ZIP
6. No slots on preferred date
7. Caller changes date before confirmation
8. Caller corrects address
9. Caller refuses confirmation; no appointment created
10. Slot becomes unavailable between offer and booking
11. Caller ID withheld
12. Database/tool failure; no false confirmation
13. Caller disconnects before booking
14. Obvious danger statement triggers safety redirect and no booking
15. Background noise/interruption does not duplicate a booking

## 19. Delivery Phases and Exit Criteria

### Phase 0 — Project foundation

Deliver:

- Monorepo skeleton
- Local setup documentation
- `.env.example` files
- Formatting, linting, tests, and CI
- Health endpoints

Exit when frontend and backend run locally and CI passes.

### Phase 1 — Data, tenant, and auth foundation

Deliver:

- MongoDB connection lifecycle
- Collections and indexes
- Seed command
- FastAPI login/logout/session verification
- Argon2id password hashing and admin-to-business resolution
- Business-scoped repository helpers

Exit when an authenticated admin can read only the seeded business and cross-tenant tests pass.

### Phase 2 — Booking engine

Deliver:

- Services and service-area logic
- Availability endpoints
- Customer upsert
- Transactional booking and cancellation
- Idempotency and concurrency tests

Exit when the backend passes the simultaneous-last-slot test and duplicate booking test.

### Phase 3 — Core dashboard

Deliver:

- Overview shell
- Appointments
- Availability
- Settings
- Five-second polling
- Loading, empty, and error states

Exit when a backend-created appointment appears without a page reload.

### Phase 4 — Vapi vertical slice

Deliver:

- Saved assistant and US number
- HMAC-authenticated server configuration
- System prompt and safety guardrail
- Four tools
- End-to-end repair booking

Exit when a real phone call creates exactly one correct appointment and the assistant never confirms before backend success.

### Phase 5 — Call records and post-call artifacts

Deliver:

- Status and end-of-call processing
- Calls list/detail
- Transcript display
- Structured-output summary
- Outcome derivation
- Appointment/customer links

Exit when the completed call, transcript, summary, and appointment appear in the dashboard within the stated target.

### Phase 6 — Remaining admin pages and polish

Deliver:

- Customers
- Services
- Optional small chart
- Responsive polish
- Accessibility pass
- Empty/demo data states
- Voice settings synchronization

Exit when the dashboard is presentation-ready and no seeded value is misleadingly shown as live data.

### Phase 7 — Deployment and rehearsal

Deliver:

- Vercel production deployment
- Always-on Render deployment
- Atlas network and credentials configuration
- Exact CORS/cookie configuration
- Production Vapi URLs and credentials
- Smoke test script and demo reset procedure
- Retention configuration

Exit when all 15 manual scenarios are recorded as pass/fail in production and all required scenarios pass twice consecutively.

## 20. Definition of Done

The MVP is done only when all are true:

- A real inbound call can book each supported service.
- Unsupported ZIPs never create appointments.
- The assistant never invents pricing or availability.
- The assistant never confirms a failed booking.
- Explicit caller confirmation is required.
- Duplicate tool calls create one appointment.
- Concurrent calls cannot overbook the final slot.
- Tenant isolation tests pass.
- Vapi and admin requests are verified server-side.
- Transcript content is safely rendered and retained according to policy.
- Safety language prevents normal booking during obvious danger scenarios.
- Calls and appointments appear in the dashboard within 10 seconds.
- The deployed backend remains awake during demos.
- CI, backend tests, and the production smoke suite pass.
- The full demo flow passes twice in succession from phone call through dashboard.

## 21. Deferred Work

After MVP validation, consider:

- SMS confirmation
- Phone rescheduling/cancellation
- Human transfer and on-call escalation
- Calendar and field-service integrations
- Technician/resource scheduling
- Multi-business onboarding and a full identity provider
- Call recordings with jurisdiction-appropriate consent
- Configurable retention and deletion workflows
- Spanish support
- Subscription billing
- SSE or WebSocket live updates
- Production-grade backups, alerting, and disaster recovery

## 22. Provider Validation Notes

The implementation decisions above were checked against current official documentation on 2026-09-17:

- Vapi custom function tools deliver `tool-calls` requests and expect a `results` array keyed by tool-call ID: <https://docs.vapi.ai/tools/custom-tools>
- Vapi server events include call metadata and end-of-call artifacts: <https://docs.vapi.ai/server-url/events>
- Vapi supports saved server/tool credentials, including HMAC and replay-protection timestamps: <https://docs.vapi.ai/server-url/server-authentication>
- Vapi recommends structured outputs for new post-call extraction and stores them on call artifacts: <https://docs.vapi.ai/assistants/call-analysis>
- Vapi notes that recording/retention and consent must be configured for applicable laws: <https://docs.vapi.ai/assistants/call-recording>
- MongoDB single-document writes are atomic, while multi-document booking consistency requires an appropriate schema or transaction: <https://www.mongodb.com/docs/manual/core/write-operations-atomicity/>
- PyMongo supports async transactions through `AsyncMongoClient`: <https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/>

Provider schemas evolve. Pin tested dependency versions, export the final Vapi assistant/tool configuration into `docs/`, and rerun contract tests before each demo release.
