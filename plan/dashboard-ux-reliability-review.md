# Dashboard Reliability and UX Review

**Status:** implementation plan only — no product code changed  
**Prepared:** September 17, 2026  
**Primary user:** owner or office administrator of a small HVAC business  
**Product stage:** MVP

## 1. Executive decision

The dashboard needs a reliability pass before a visual redesign. The current interface is not merely hard to read: several values are incorrect because production Vapi events do not match the payload shape assumed by the backend, completed appointments are excluded from the booked count, and availability entered by an administrator is interpreted in the administrator's browser timezone instead of the business timezone.

The revised dashboard should answer four questions within a few seconds:

1. How many calls did the receptionist handle?
2. How many calls became appointments?
3. What appointments are next, and what needs action?
4. Is there enough bookable availability?

Do not add earnings, prices, quotes, job value, or revenue charts in the MVP. The assistant does not collect reliable pricing, so an earnings display would create false confidence. Focus the analytics on calls, bookings, completed visits, outcomes, and availability.

## 2. Evidence from the current system

This review used the repository, the running local frontend/backend, current MongoDB-backed API responses, three recent Vapi call records, and current Vapi documentation.

### Confirmed production defects

| Priority | Finding | Evidence | User impact |
|---|---|---|---|
| P0 | Today's booked count excludes appointments whose current status is no longer `confirmed`. | `dashboard_service.summary()` filters by both `created_at` and `status: confirmed`. Live data contains two appointments created today—one confirmed and one completed—while the summary returns one. | The counter can move from two back to one after an appointment is marked complete. The label says “booked,” but the query measures “still confirmed.” |
| P0 | Call time and end-state fields are read from the wrong Vapi payload level. | The handler reads `call.startedAt`, `call.endedAt`, `call.endedReason`, and `call.status`. Current Vapi end-of-call messages expose important lifecycle fields at the message level, and status updates expose `message.status`. Recent remote Vapi records are ended and have valid times, while local call documents have no `started_at`/`ended_at` and remain `queued`. | Finished calls do not increment “Calls today,” duration and end reason are blank, and recent activity can show a completed call as in progress. |
| P0 | Structured output extraction does not unwrap the current `{name, result}` format. | Current Vapi records store each structured output as an object with `name` and `result`; the application treats the wrapper as the business result. | Summary and intent stay pending or empty even when Vapi produced them. |
| P0 | Availability entry uses the browser timezone, not the business timezone. | `new Date(date + time)` is created in the administrator's local timezone, but the backend and assistant use `America/Chicago`. A live custom window is 11:00 PM–1:00 AM Central, consistent with entering 9:00 AM–11:00 AM from Pakistan. | The administrator can see one time while callers are offered another date/time. This can create overnight or previous-day bookings. |
| P0 | A transient database failure can permanently lose a webhook event. | An integration event is claimed before the related call write. The endpoint catches a persistence failure and still returns success. A retry then looks like a duplicate. | A call can finish successfully but never be repaired in the dashboard. |
| P1 | The weekly chart is incomplete and timezone-dependent. | It fetches only the latest 100 calls, aggregates in the browser, uses the browser's local date boundaries, and depends on missing `started_at` values. | Bars can be zero, truncated, or assigned to the wrong day. |
| P1 | Recent activity duplicates one customer event. | A booked call and its appointment are rendered as two unrelated feed items. Caller identity is often “Unknown caller” because lifecycle parsing is incomplete. | The feed looks noisy and is difficult to scan. |
| P1 | Appointment rows omit the information needed to run the day. | The list shows schedule, service, source, and status, but not customer, phone, address, or issue. | The owner must open every appointment to understand who is coming and why. |
| P1 | Availability management does not match the administrator's mental model. | A long 14-day card grid has one form at the top, no date grouping, no calendar/agenda view, no recurring creation, no edit-capacity control, no delete/close distinction, and no timezone label. | Adding, finding, closing, or understanding a slot is slow and error-prone. |
| P1 | Address fields are inconsistent. | Stored appointment/customer data uses `zip_code`, while the frontend formatter expects `zip`. | Postal codes can disappear from otherwise valid addresses. |
| P2 | The UI exposes implementation language instead of operational language. | Examples include “Source,” `ai_phone`, “window,” raw outcome labels, and a continuously changing “Last updated” timestamp. | The interface feels technical rather than like a simple service-business workspace. |

### Why the current green tests are not enough

- The unit suite passes, but its end-of-call fixture places lifecycle fields inside `call`, matching the old assumption rather than the current production event.
- The structured-output test uses the business result directly instead of Vapi's current `{name, result}` wrapper.
- There is no test that compares an actual remote Vapi record with the persisted call document.
- There is no test that marks a booked appointment completed and asserts that “Appointments booked today” remains unchanged.
- There is no cross-timezone browser test for availability creation.

## 3. Product principles

1. **Correct before decorative.** Never visualize data that has not been given an explicit definition and verified against the source records.
2. **One label, one meaning.** “Booked today” means appointments created today, regardless of their later status. “Completed” means the visit was marked complete during the selected period.
3. **Business time everywhere.** Entry, API boundaries, grouping, labels, charts, and empty states use the business IANA timezone. Show the timezone near every scheduling control.
4. **Make exceptions visible.** Failed bookings, calls still processing, stale unknown outcomes, and low availability should be easier to find than healthy records.
5. **Use operational language.** Prefer “Booked by AI receptionist,” “Open,” “Full,” and “Closed to new bookings” over database or integration terms.
6. **Progressive detail.** The overview communicates the state of the business; list pages support exploration; detail pages provide transcript and full context.
7. **No invented money.** Omit earnings and price-related UI until the product has a trustworthy job-value source.

## 4. Metric contract

Metric definitions must live next to backend aggregation code and be repeated as short help text in the UI.

| Metric | Exact MVP definition | Time field | Notes |
|---|---|---|---|
| Calls answered | Distinct inbound calls with a trusted `started_at` in the business-local period. | `calls.started_at` | Do not count queued calls that never started. |
| Calls completed | Calls with a trusted `ended_at` in the business-local period. | `calls.ended_at` | Useful for reconciliation and processing state, not necessarily a top card. |
| Appointments booked | Appointments created in the period, regardless of current status. | `appointments.created_at` | A later completion or cancellation must never rewrite history. |
| Booking rate | Calls started in the period that have a linked appointment divided by ended calls started in the period. | `calls.started_at` | Show the numerator and denominator in help text, for example “2 of 5 completed calls booked.” Exclude calls still in progress. |
| Completed visits | Appointments whose transition to `completed` occurred in the period. | new `completed_at` | Do not infer completion from `updated_at`. |
| Upcoming visits | `confirmed` appointments with `start_at >= now`. | `appointments.start_at` | Sort by scheduled start, ascending. |
| Available openings | Enabled future slots where `booked_count < capacity`. | `availability_slots.start_at` | Surface low coverage as an attention item. |

Add `completed_at`, `cancelled_at`, and `no_show_at` timestamps during status transitions. Keep the current `status` for fast filtering, but do not use it to rewrite historical booked counts.

## 5. Proposed information architecture

Keep the existing sidebar concept, but make the task hierarchy clearer:

1. **Overview** — operational health and next actions
2. **Appointments** — today's schedule, upcoming work, and visit statuses
3. **Availability** — when the receptionist may offer visits
4. **Calls** — call history, outcomes, summaries, and transcripts
5. **Customers**
6. **Services**
7. **Settings**

Appointments should appear before Calls because the primary business outcome is scheduled work. Rename the availability navigation hint or page subtitle to “Times the AI receptionist can offer callers.”

## 6. Overview redesign

### Page hierarchy

```text
Overview                                      Today • Sep 17 • Central Time
The latest activity from your AI receptionist       Updated just now  [Refresh]

[ Needs attention: 1 call could not be fully processed                    ]

[ Calls answered ] [ Appointments booked ] [ Booking rate ] [ Visits completed ]
[       5        ] [          2          ] [ 40% • 2 of 5 ] [         1        ]

[ Calls and bookings — Last 7 days            ] [ Appointment status — 7 days ]
[ grouped daily bars + exact tooltip           ] [ exact counts + simple bars  ]

[ Today's schedule / Next appointments         ] [ Recent calls                ]
[ time, customer, service, status, quick action] [ caller, outcome, time       ]
```

### Header

- Title: **Overview**
- Subtitle: “The latest activity from your AI receptionist.”
- Show an explicit business-local date and friendly timezone label, such as “Today · Sep 17 · Central Time.”
- Replace the seconds-level polling timestamp with one calm state:
  - “Updated just now”
  - “Updating…”
  - “Updates paused — Retry”
- Include a manual Refresh button. Keep five-second polling for the MVP, but fetch one consistent overview payload rather than three independent requests.

### Attention strip

Only render this when action is useful. Candidate items:

- booking failures in the last 24 hours;
- ended calls still missing final details after two minutes;
- unknown call outcomes older than two minutes;
- no open availability in the next three business days;
- webhook reconciliation failures.

Each item must link to a filtered list and use plain language, for example: “1 finished call is still processing. Review call.” Do not show internal exception names.

### KPI cards

Use four cards in this order:

1. **Calls answered today**
2. **Appointments booked today**
3. **Booking rate today** — include “2 of 5 completed calls” below the percentage
4. **Visits completed today**

Remove **New customers** from the primary row. It can remain a secondary insight later, but it does not answer the owner's immediate operational questions.

Card rules:

- The whole card links to the matching filtered page.
- Add a one-line definition via visible helper text or an accessible info control.
- Use icons sparingly; the number and label should dominate.
- Do not show percentage-change arrows until there is enough history and the comparison period is clearly named.
- Never use green to mean both “booked” and “healthy system.” Preserve consistent status colors across pages.

### Chart 1: Calls and bookings

Replace the current client-derived call chart with backend-aggregated daily data.

- Title: **Calls and bookings**
- Subtitle: “Daily totals in Central Time · Last 7 days”
- Visual: grouped vertical bars, one neutral/blue series for answered calls and one teal series for booked appointments.
- Use a zero baseline and integer ticks.
- Label the first and last date; use short weekday labels for intervening days.
- Tooltip: full date, “Calls answered: 5,” “Appointments booked: 2,” and “Booking rate: 40%.”
- A 7-day/30-day toggle may be added, but 7 days is the default.
- Add a concise text summary above or below the chart, such as “12 calls produced 5 appointments in the last 7 days.”
- Provide the same series in an accessible table or expandable “View data” region.
- On sparse data, render zero-state axes and a helpful message rather than a visually broken chart.

### Chart 2: Appointment status

Use a compact list of horizontal bars rather than a donut chart. Length and position are easier to compare than angles.

- Title: **Appointment status**
- Subtitle: “Visits scheduled in the next 7 days”
- Rows: Confirmed, Completed, Cancelled, No-show.
- Show an exact count next to every row.
- Use both text labels and color; color must not be the only status signal.
- Clicking a row opens the appointments page with the matching range and status.

If there is not enough space, keep this as exact counts with small bars. Do not add decorative charts that do not improve a decision.

### Today's schedule

Each row should show:

- business-local time window;
- customer name and callback phone;
- service and short issue summary;
- status;
- quick action menu for eligible appointments: Mark complete, Mark no-show, Cancel;
- link to full appointment detail.

If today is empty, show the next confirmed appointment and a link to availability. The primary empty-state action should be “Review availability.”

### Recent calls

Show one row per call, not a second duplicate appointment event:

- caller name when linked, otherwise formatted phone or “Unknown caller”;
- relative time with exact time available;
- outcome in customer-facing language;
- duration;
- a processing state when final details are not yet ready.

If a call booked an appointment, show “Appointment booked” with a link inside the same row. Remove the current merged activity feed after these two operational lists exist.

## 7. Appointments redesign

### Default view

Open on **Today**, then provide tabs with counts:

- Today
- Upcoming
- Past
- Cancelled
- All

Within a tab, group appointments by business-local date and sort by scheduled start time. Do not use MongoDB insertion order as the user's schedule order.

### List fields

Desktop rows should include:

- time;
- customer name and phone;
- service;
- short issue or service address;
- status;
- source shown as “AI receptionist” or “Manual” only when useful;
- row action menu.

On mobile, use stacked appointment cards with the same information in the same order. Keep the primary action visible without horizontal scrolling.

### Filters and search

- Search customer name or phone.
- Filter by service and status.
- Date range control for All/Past.
- Active filters appear as removable chips with a single “Clear all” action.
- Filter state should be represented in the URL so links from overview cards produce the same view after refresh.

### Actions

- Keep explicit actions: Mark complete, Mark no-show, Cancel appointment.
- Add a confirmation step for cancellation and explain that the slot becomes available again.
- Provide a short undo path for accidental completion/no-show where the transition is safe.
- Support multi-select only for safe, common work:
  - mark selected past confirmed appointments complete;
  - mark selected past confirmed appointments no-show.
- Never provide a blind “complete all” action across dates. Show a review count and affected appointments before a bulk status change.
- A manual appointment creation flow is a separate post-MVP story unless the owner confirms it is needed; do not mix it into availability creation.

### Detail page

Reorder the content for operational use:

1. status and appointment actions;
2. schedule and service;
3. customer name, clickable phone, complete address;
4. issue description;
5. source and linked call;
6. status history/audit timestamps.

The current detail page does not display the stored issue or service address. Add them. Normalize one address field name (`zip_code` is the existing backend convention) across API and frontend types.

## 8. Availability redesign

### Mental model

Use three distinct terms consistently:

- **Open** — the receptionist can offer this time.
- **Full** — capacity has been booked.
- **Closed** — the administrator intentionally stopped new bookings; existing appointments remain.

Avoid using “completed” for availability. Completion belongs to an appointment, not a slot.

### Page layout

- Title: **Availability**
- Subtitle: “Times the AI receptionist can offer callers.”
- Persistent timezone label: “All times are shown in Central Time (America/Chicago).”
- Primary action: **Add availability**
- Secondary action: **Create repeating schedule**
- View switch: **Week** and **Agenda**
- Date navigation: Previous week, Today, Next week

Desktop week view:

- one column per day;
- working-hour range only, not a full 24-hour grid;
- clear slot blocks showing time, occupancy, and state;
- click an empty time range to prefill the add drawer;
- click a slot to open details/edit controls.

Mobile agenda view:

- group by date;
- show a daily header with “3 open · 1 full”;
- show compact rows in chronological order;
- keep Add availability sticky or easy to reach.

### Add availability drawer/dialog

Fields:

- date;
- start time;
- end time;
- capacity, default 1;
- visible timezone;
- final sentence preview: “Callers can book Thu, Sep 18, 9:00 AM–11:00 AM Central Time.”

Validation:

- future time in the business timezone;
- end after start;
- within working hours, or require explicit confirmation for an override;
- no overlap with another enabled slot unless the product intentionally supports combined capacity;
- duration supports at least one active service;
- clear conflict message with a link/highlight to the existing slot.

### Repeating schedule flow

This should be the easiest way to configure normal availability:

1. Choose weekdays.
2. Choose start/end working hours.
3. Choose slot duration, defaulting to the active service duration (currently two hours).
4. Choose capacity, default 1.
5. Choose an end date or number of weeks.
6. Preview exactly which slots will be created, skipped, or conflict.
7. Confirm once.

Make the operation idempotent so retrying does not create duplicates.

### Edit, close, and remove behavior

- **Edit** capacity for future slots; never allow capacity below existing bookings.
- **Close to new bookings** is reversible and is the default removal action for a slot with bookings.
- **Delete** is available only for an empty future slot and requires confirmation.
- A full slot can be closed, but the UI must explain that existing appointments are unaffected.
- Multi-select may support “Close selected” and “Reopen selected.”
- Never silently delete or cancel appointments when availability changes.

### Availability health

At the top of the page, show a compact summary:

- next open appointment;
- open slots in the next 7 days;
- days with no availability;
- an alert if there are no open slots in the next three business days.

## 9. Calls experience

The Calls page should remain an audit and coaching surface, not the primary dashboard.

- Default sort: most recent trusted start time.
- Status filters: Processing, Appointment booked, Information only, Could not book, Disconnected, Safety redirect.
- Replace internal outcome wording with short plain-language labels.
- Show a processing row immediately after a call starts; update the same row when the call ends.
- On detail, show one consistent final outcome. Do not expose “derived” versus “reported” language to the owner unless there is an internal diagnostics mode.
- If final data is still pending after two minutes, show “Some call details are delayed” and offer Retry sync.
- Once Vapi data is normalized, restore caller, time, duration, end reason, summary, and transcript.

## 10. Backend and data plan

### 10.1 Normalize Vapi events at the boundary

Extend `VapiServerMessage` so downstream services use normalized fields rather than reading provider dictionaries repeatedly:

- `status = message.status ?? call.status`
- `started_at = message.startedAt ?? call.startedAt`
- `ended_at = message.endedAt ?? call.endedAt`
- `ended_reason = message.endedReason ?? call.endedReason`
- `transcript = artifact.transcript ?? message.transcript ?? call.transcript`
- `messages = artifact.messages ?? message.messages ?? call.messages`
- `structured_output = newest structuredOutputs[*].result`, with legacy fallbacks

Retain the raw message only for short-lived structured diagnostics; do not log transcripts or customer PII.

### 10.2 Make webhook processing durable

- Separate “received” from “processed” in `integration_events`.
- Claim and persist the call update atomically where possible, or mark the event processed only after the call write succeeds.
- Return a 5xx response for retryable lifecycle persistence failures; current Vapi guidance says server errors are retried.
- Keep tool-call responses HTTP 200 with structured tool results because tool calls have different response rules.
- Make every lifecycle handler idempotent by business, call ID, event type, and provider timestamp/status.
- Handle out-of-order delivery: an end report may arrive before or after an ended status update without losing richer fields.

### 10.3 Reconciliation and repair

Add an idempotent reconciliation service that fetches the remote Vapi call by ID when a local call is ended/old but incomplete. It should hydrate:

- status and lifecycle timestamps;
- duration calculated from trusted timestamps;
- end reason;
- transcript/messages;
- unwrapped structured output;
- summary and intent;
- appointment linkage and derived outcome.

Run it:

- on call detail only as a fallback, not as the sole repair mechanism;
- periodically for incomplete calls from the last 24 hours;
- manually via an admin “Retry sync” action;
- once as a backfill for existing incomplete call documents.

Store retry count, last attempt, and last safe error code for diagnostics. Do not display provider secrets or raw errors to the business user.

### 10.4 Overview API

Replace three client requests and client-side aggregation with a business-timezone-aware endpoint, for example:

`GET /api/v1/dashboard/overview?trend_days=7`

Suggested response sections:

- `meta`: business timezone, local date, generated timestamp;
- `today`: calls answered, calls completed, appointments booked, booking numerator/denominator/rate, visits completed;
- `trend`: one row per local calendar day with calls, bookings, and booking rate;
- `appointment_status`: exact counts for the next seven days;
- `attention`: typed actionable items and target URLs;
- `schedule`: today's appointments or the next upcoming appointments;
- `recent_calls`: concise call rows.

All grouping must happen against business-local day boundaries in the backend. Do not fetch the latest 100 records and call that a weekly total.

### 10.5 Appointment query DTO

Return a purpose-built list DTO rather than exposing raw documents. Include:

- appointment ID and time window;
- status and relevant transition timestamp;
- service name/slug;
- issue summary;
- customer ID, name, phone;
- service address using one normalized postal field;
- source label;
- linked call ID.

Add database indexes for the actual filters/sorts introduced by the UI, especially business + start time + status and business + created time.

### 10.6 Availability API

- Accept a local date, local start/end time, and explicit business timezone semantics, or require offset-aware timestamps generated with the business timezone. Never infer the administrator's browser timezone.
- Add a preview endpoint for repeating schedule creation.
- Add an idempotent bulk-create endpoint.
- Add delete for empty future slots only.
- Add overlap validation and a stable conflict error contract.
- Preserve transactional capacity rules for cancellation and rebooking.

## 11. Visual and interaction direction

The existing blue/neutral foundation can remain. The redesign should feel calm, professional, and operational rather than decorative.

- Use a white content surface on a quiet cool-gray background.
- Keep one blue primary action color.
- Reserve green for successful/available, amber for attention, red for destructive/failure, and gray for closed/cancelled.
- Reduce icon-heavy KPI treatments; emphasize labels and tabular numbers.
- Use sentence case for chart titles and controls.
- Increase spacing between page sections, but tighten rows within a related schedule group.
- Use consistent 12–14 px supporting text and clear 16–24 px hierarchy.
- Use visible focus states, 44 px touch targets on mobile, keyboard-operable menus/dialogs, and logical heading order.
- Charts must have text equivalents, sufficient contrast, and must never rely on color alone.
- Respect reduced-motion preferences; avoid decorative chart animation on every five-second poll.

## 12. Implementation sequence for Luna

Do not begin the visual redesign until Slice 1 passes against a real call fixture.

### Slice 1 — P0 data correctness

1. Add current Vapi payload fixtures based on the documented and observed shapes.
2. Normalize top-level lifecycle fields and structured output results.
3. Correct status-update fingerprints and persistence.
4. Make lifecycle failures retryable instead of acknowledging lost writes.
5. Change booked-today to count appointments by `created_at` regardless of current status.
6. Add transition timestamps.
7. Fix address-field normalization.
8. Backfill recent incomplete calls from Vapi.

**Exit gate:** the three recent remote ended calls reconcile locally with start/end/duration; today's two appointments still produce a booked count of two when one is completed.

### Slice 2 — Timezone-safe availability

1. Fetch/expose the business timezone on the availability page.
2. replace browser-local conversion with business-time conversion;
3. add server validation for overlaps and working hours;
4. add edit, close/reopen, and empty-slot delete contracts;
5. add repeating-schedule preview and idempotent creation.

**Exit gate:** with the test browser set to Asia/Karachi, creating Sep 18 at 9:00 AM for an America/Chicago business persists and is offered as Sep 18 at 9:00 AM Central.

### Slice 3 — Aggregation API

1. Implement the metric contract and business-local trend aggregation.
2. Return one consistent overview payload.
3. Add attention items and filtered target URLs.
4. Add endpoint tests for empty, sparse, and mixed-status days.

**Exit gate:** API counts reconcile exactly with source collections for today and the prior seven days.

### Slice 4 — Overview UI

1. Build the new header/update state and attention strip.
2. Replace KPI cards and make them drill down.
3. Replace the chart with calls-and-bookings bars plus accessible data.
4. Add appointment-status bars.
5. Add today's schedule and recent calls; remove duplicate activity feed.

**Exit gate:** a first-time business owner can identify today's calls, bookings, completed visits, next appointment, and any failure without opening another page.

### Slice 5 — Appointments UI

1. Add Today/Upcoming/Past/Cancelled/All URL-backed tabs.
2. Add joined list DTO, customer search, service/status filters, and date grouping.
3. Add quick row actions and safe bulk completion/no-show.
4. Rework the detail hierarchy and show issue, address, linked call, and status history.

**Exit gate:** the owner can find a customer appointment and mark a past visit complete in two clear actions.

### Slice 6 — Availability UI

1. Build week and agenda views.
2. Build timezone-explicit add/edit flow with final preview sentence.
3. Build repeating-schedule preview.
4. Add slot detail, close/reopen, delete-empty, and bulk close/reopen.
5. Add availability-health summary.

**Exit gate:** a first-time user can create next week's normal working availability, close one slot, and understand which slots are open/full/closed without instruction.

### Slice 7 — Hardening and polish

1. Responsive behavior at 360, 768, 1024, and 1440 px.
2. Keyboard and screen-reader pass.
3. Contrast and non-color status pass.
4. Empty/loading/error/stale/processing states.
5. Remove chart animation during polling updates.
6. Production smoke with two consecutive real bookings.
7. Update `feature-ledger.md`, `decisions.md`, and `release-checklist.md` to match verified behavior.

## 13. Acceptance criteria

### Reliability

- A successfully committed appointment increments “Appointments booked today” within one polling interval, without waiting for the call to end.
- Marking that appointment completed, cancelled, or no-show does not reduce the historical booked count.
- A Vapi ended call appears as ended with correct start, end, duration, end reason, summary, and transcript after reconciliation.
- A retry of any lifecycle event does not create duplicate calls or appointments.
- A temporary database failure produces a retryable delivery path and eventually converges.
- Two complete phone-to-dashboard bookings pass consecutively.

### Dashboard comprehension

- Every card states its period and has one unambiguous definition.
- Chart totals equal the visible source list for the same period/filter.
- The overview contains no revenue, earnings, pricing, or job-value UI.
- No customer event is duplicated in Recent calls and Today's schedule as a generic activity item.
- Processing and stale states are distinguishable from zero.

### Appointments

- Default Today view is sorted by scheduled time in the business timezone.
- Customer, phone, service, issue/address, and status are scannable without opening every row.
- Cancelling explains that capacity will be released.
- Bulk completion previews the affected appointments and cannot include future or already-final appointments.

### Availability

- All visible and entered times use the business timezone, even when the browser is elsewhere.
- Open, Full, and Closed are visually and textually distinct.
- A booked slot cannot be deleted.
- Closing a booked slot does not cancel its appointment.
- Repeating creation previews conflicts and is safe to retry.

### Accessibility and responsive behavior

- All features are keyboard operable.
- Focus is trapped and returned correctly for drawers/dialogs.
- Charts have a text summary and accessible data equivalent.
- Status is never communicated only by color.
- The primary schedule actions remain usable at 360 px width and 200% zoom.

## 14. Test matrix

### Backend

- Current Vapi status event with top-level `status`.
- Current end-of-call report with top-level times/reason and `{name, result}` structured output.
- Legacy payload fallbacks.
- Queued → in-progress → ended, including duplicate and out-of-order events.
- Persistence failure before/after event claim.
- Remote reconciliation of an incomplete local call.
- Appointment booked count after confirmed → completed/cancelled/no-show.
- Local-day boundaries across DST start/end.
- Availability creation where browser and business timezones differ.
- Overlapping, past, too-short, and capacity-below-bookings slot changes.
- Repeating schedule retry/idempotency.

### Frontend

- Overview empty, sparse, normal, and high-volume data.
- Processing, stale, paused polling, and recovered states.
- Chart keyboard/text alternative and tooltip labels.
- Appointment tabs and URL-preserved filters.
- Mobile appointment cards and availability agenda.
- Add/edit/close/delete availability flows with explicit timezone preview.
- Bulk appointment action review and error recovery.

### Live smoke

1. Start from a known empty demo state.
2. Call once and book an appointment.
3. Verify call processing row appears, then becomes ended.
4. Verify booked count becomes one and appointment appears once.
5. Mark it completed; booked remains one and completed becomes one.
6. Call again and book a different slot.
7. Verify booked becomes two within one poll and both chart/list totals match.
8. Verify summary/transcript and appointment linkage for both calls.

## 15. Observability

Add structured, non-PII events for:

- webhook received/processed/retried/failed;
- call reconciliation attempted/succeeded/failed;
- call finalization latency from remote `ended_at` to local complete document;
- appointment commit to overview visibility latency;
- availability bulk preview/create conflicts;
- count of stale incomplete calls.

Recommended MVP alerts:

- any end-of-call persistence failure;
- any call incomplete more than two minutes after remote end;
- dashboard/source count mismatch in the smoke test;
- no open availability in the next three business days.

## 16. Research applied

- [GOV.UK dashboard guidance](https://brand.design-system.service.gov.uk/data/dashboards/) recommends a careful hierarchy, concise explanation, and support for both learning and exploration.
- [GOV.UK data-visualization principles](https://brand.design-system.service.gov.uk/data/) emphasize clarity, accessibility, accuracy, consistent intervals, and alternatives to color-only meaning.
- [GOV.UK chart guidance](https://brand.design-system.service.gov.uk/data/charts/) recommends titles/subtitles that state the measure and period, clear axes, and restrained interaction.
- [Carbon dashboard guidance](https://carbondesignsystem.com/data-visualization/dashboards/) recommends limiting metrics, consistent color assignment, white space, and linked drill-down behavior.
- [Nielsen Norman Group's dashboard research](https://www.nngroup.com/articles/dashboards-preattentive/) supports using length and 2D position for quantities that must be understood quickly; this is why the status design uses bars instead of a donut.
- [ServiceNow's appointment-calendar pattern](https://horizon.servicenow.com/workspace/components/now-appointment-calendar?release=zurich) supports day/week scheduling views and explicit slot selection for appointment work.
- [Vapi server-event documentation](https://docs.vapi.ai/server-url/events) documents message-level status and end-of-call fields plus the end-of-call artifact.
- [Vapi structured-output documentation](https://docs.vapi.ai/assistants/structured-outputs-examples) documents the current `{name, result}` wrapper.
- [Vapi webhook response guidance](https://docs.vapi.ai/cli/webhook) states that 5xx responses are retryable, supporting the durable lifecycle-processing change.

## 17. Explicit non-goals for this MVP pass

- pricing, estimates, revenue, earnings, profit, or payment collection;
- technician dispatch and route optimization;
- calendar/CRM integration;
- customer self-service booking page;
- advanced cohort analytics or forecasting;
- replacing five-second polling with SSE/WebSockets;
- redesigning voice conversation behavior except where required to restore correct dashboard data.

## 18. Definition of done

This initiative is done only when the reliability exit gates pass, the new dashboard and scheduling interfaces meet the acceptance criteria, and two consecutive real phone bookings produce matching data in Overview, Calls, Appointments, and Availability. A visual redesign with incorrect counters is not complete.
