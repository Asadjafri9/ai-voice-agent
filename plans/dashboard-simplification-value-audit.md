# Dashboard simplification and client-value audit

**Prepared:** September 19, 2026  
**Scope:** the supplied overview screenshot plus the current frontend and dashboard API implementation  
**Audience:** product, design, and engineering  
**Goal:** make the value of the AI receptionist obvious to an HVAC owner, while removing low-value UI and implementation complexity

## 1. Executive conclusion

The dashboard is functionally broad, but it is not yet value-first. It leads with four **today-only** metrics that can all be zero, even when the same screen contains strong historical proof (the supplied screenshot shows **8 calls and 5 appointments in the last 7 days**). The result is a visual contradiction: the first thing a client sees is “0, 0, 0%, 0,” while the evidence that the product is working is smaller and farther down the page.

The dashboard should make one statement immediately:

> **Your AI receptionist handled 8 calls and booked 5 appointments in the last 7 days — a 63% call-to-booking rate.**

Then it should answer only two follow-up questions:

1. What needs my attention now?
2. What appointments are coming next?

The current product also carries more operational surface area than this MVP has earned: seven primary navigation destinations, two analytics panels, bulk appointment actions, two availability views, bulk slot controls, a multi-step repeating-schedule preview, capacity editing, customer pages, and live polling nearly everywhere. Some safeguards are valuable and should stay, but much of the surrounding machinery dilutes the product's core promise.

### Recommended product shape

- Make **Last 7 days** the default value period; retain Today and Last 30 days as explicit choices.
- Replace the four today cards plus two large analytics panels with one value summary, three compact metrics, and a small trend available on demand.
- Put **Needs attention** and **Next appointments** above historical analytics.
- Reduce primary navigation from seven destinations to four: **Home, Appointments, Calls, Availability**. Move Business, Services, and Assistant under one **Setup** area. Remove Customers from primary navigation.
- Remove write actions from Home. Home explains value and routes users to the correct workflow; appointment changes belong in Appointments.
- Make availability default to a simple weekly schedule plus exceptions. Hide capacity, bulk selection, and the alternate view until actual usage proves they are needed.
- Poll only data that can reasonably change while the user is watching it. Configuration screens should fetch on entry and after a save.
- Fix drill-down, date-boundary, filtering, and aggregation defects before judging the redesign with clients.

## 2. What was audited

### Evidence used

- Supplied desktop screenshot of Overview at 2548 × 1386.
- Product intent in `docs/product-brief.md`.
- Current Overview, Appointments, Availability, Calls, Customers, Services, and Settings screens.
- Shared navigation, polling, states, formatting, and UI components.
- Dashboard, appointments, and availability API/service implementations.
- Production frontend build output.

### Verification performed

- `npm run build` completed successfully.
- The Overview route is **114 kB page code / 235 kB first-load JavaScript**, while the other dashboard list routes are roughly 120–128 kB first load. The charting dependency is the main visible differentiator.
- A full backend test run was started and interrupted after 3:09 because it was unusually slow; **10 tests had passed** and no failures were reported before interruption. This is not a full green test result.

### Limits of this audit

This is a heuristic and code audit, not a substitute for customer research. It does not include observed client sessions, analytics, production response-time traces, or a verified live backend session. Recommendations marked “validate” depend on actual appointment volume or operating model.

## 3. Product test: what value should be obvious?

The product brief says the buyer is an HVAC business owner evaluating whether the AI receptionist can answer missed calls and turn qualified requests into appointments. The dashboard therefore has one primary value chain:

```text
Inbound call → AI answered → caller need understood → appointment booked → visit scheduled
```

The interface should distinguish three kinds of information:

| Layer | User question | Examples |
|---|---|---|
| Value proof | “Is this paying off?” | calls handled, appointments booked, transparent call-to-booking rate |
| Action | “What needs me?” | failed booking, no availability, delayed call processing |
| Operations | “What happens next?” | next appointment, customer, service, time, address |

Today the Overview gives all three layers similar visual weight. The proposed design makes value proof first, exceptions second, and operations third. Detailed configuration and historical exploration remain available but are not part of the initial scan.

## 4. Severity scale

- **P0 — trust/value defect:** can make a user misunderstand performance or reach the wrong records.
- **P1 — major simplification:** materially reduces cognitive or implementation load.
- **P2 — polish/consistency:** improves comprehension, accessibility, or maintainability.
- **Validate:** do not remove until actual customer behavior or business rules confirm the assumption.

## 5. Findings and corrections

### 5.1 Overview and value communication

| Priority | Gap | Evidence | Correction |
|---|---|---|---|
| P0 | The strongest value is visually buried under zero today metrics. | In the screenshot the top row reads 0 / 0 / 0% / 0, while the chart text says 8 calls produced 5 appointments. | Default the value summary to Last 7 days. Show the period in every metric and offer Today / 7 days / 30 days. Never silently mix periods on one hierarchy level. |
| P0 | KPI drill-downs do not reproduce the number clicked. | `frontend/app/dashboard/page.tsx:151-169` links today calls to all Calls, today bookings to all Appointments, and completed today to all past completed appointments. | Pass explicit business-local `from`, `to`, and outcome/status query parameters. Add an integration test that the destination total equals the source metric. |
| P0 | Alert links into Calls are ignored. | The backend emits `/dashboard/calls?outcome=booking_failed`; `frontend/app/dashboard/calls/page.tsx:24-44` initializes local state to empty and never reads the URL. | Make the URL the source of truth for Calls filters, as Appointments already attempts to do. |
| P0 | “Processing” filtering can produce a false empty state. | `calls/page.tsx:31-62` fetches only the first 25 unfiltered calls and filters processing calls in the browser. If none of those 25 are processing, pagination is hidden by the empty state. | Filter processing on the server, include it in the URL, and paginate the filtered result. |
| P0 | Appointment date range inputs are interpreted as UTC, not business-local days. | `appointments/page.tsx:254-261` appends `T00:00:00Z` / `T23:59:59Z`, even though the interface says data is grouped in business time. | Send local dates as dates and convert with `local_day_bounds` on the backend. Test America/Chicago across DST boundaries. |
| P1 | Four top-level KPIs overstate the importance of operational bookkeeping. | “Visits completed today” depends on a manual status update and does not prove receptionist value. | Use three primary metrics: Calls handled, Appointments booked, Call-to-booking rate. Move completed visits into Appointments or a secondary operations summary. |
| P1 | The chart explains history better than the KPIs but consumes a large card and a chart library. | `page.tsx:173-248`; build output shows Overview at 114 kB page code. | Start with a sentence and compact totals. Use a seven-column micro-trend or CSS bars only if trend direction matters. Put the detailed chart/table behind “View trend.” Remove Recharts if no other screen needs it. |
| P1 | The Appointment status panel is largely empty and not decision-oriented. | In the screenshot it occupies half a row to show four zeros and “No visits scheduled.” | Replace it with “Next appointments” or “Availability coverage.” When empty, show one action: Add availability. Status breakdown belongs on Appointments. |
| P1 | Important operational content sits below the fold. | At the supplied viewport, Next appointments and Recent calls are not visible. | Put Needs attention and Next appointments immediately below the value summary. Move trend/history lower or collapse it. |
| P1 | Home performs destructive/operational actions. | `page.tsx:97-112` and `328-355` implement complete, no-show, and cancel on the overview. | Remove these controls from Home. Link the row to Appointment detail, where context and confirmation are available. This removes duplicated mutation and dialog logic. |
| P1 | The page explains metric mechanics more prominently than client outcomes. | Every KPI includes a definition; the rate card includes both numerator text and a second definition. | Keep one short clarification for the rate, expose full metric definitions via an info control, and use the saved space for the outcome statement. |
| P1 | The status widget mixes a future schedule cohort with final statuses. | Backend `dashboard_service.py:273-288` groups appointments whose start is in the next seven days by confirmed/completed/cancelled/no-show. “Completed future visit” is not a meaningful normal state. | Remove this widget. If retained, use mutually useful cohorts: upcoming confirmed, cancelled in period, completed in period, no-shows in period—with independent timestamp definitions. |
| P2 | “Updated just now · auto” and a manual Refresh button compete with the actual value. | Visible in the top-right of the screenshot and generated by `PollStatus`. | Hide freshness during healthy operation. Show “Updating” only while active and “Couldn’t update — Retry” on failure. Keep exact freshness in an accessible tooltip if needed. |
| P2 | Empty states consume the same footprint as populated analytical cards. | Appointment status remains a tall empty card. | Collapse empty secondary modules into a single inline message with a relevant action. |

### 5.2 Navigation and information architecture

| Priority | Gap | Why it is costly | Correction |
|---|---|---|---|
| P1 | Seven equal-weight destinations imply seven equally important jobs. | Overview, Appointments, Availability, Calls, Customers, Services, and Settings compete in the sidebar. | Primary: Home, Appointments, Calls, Availability. Secondary “Setup”: Business, Services, Assistant. |
| P1 | Customers duplicates context already present in calls and appointments. | Customer records are auto-created and offer little independent action in the MVP. | Remove Customers from primary navigation. Keep linked customer detail from an appointment/call, or add global search later if usage requires it. |
| P1 | Services is setup, not daily operations. | It is placed beside high-frequency pages and polls every five seconds. | Move Services under Setup and fetch on entry/after mutation. |
| P2 | “Admin dashboard” describes software, not the job it performs. | Sidebar subtitle in `components/sidebar.tsx`. | Use “AI receptionist” or omit the subtitle. Add a compact status only when setup is incomplete or disconnected. |
| P2 | “Overview” is generic. | It does not reinforce the promise. | Rename to Home, or retain Overview but give it a value-led headline such as “Your receptionist at a glance.” |

### 5.3 Appointments

| Priority | Gap | Evidence | Correction |
|---|---|---|---|
| P1 | The list exposes five tabs, four filters, filter chips, date range, row actions, checkboxes, and bulk actions at once. | `appointments/page.tsx` is 656 lines; controls occupy lines 384–518. | Default to Today. Keep three views: Today, Upcoming, History. Put search and less-used filters in a “Filter” popover/drawer. |
| P1 | Bulk complete/no-show is built before volume justifies it. | Selection logic, eligible-ID calculation, confirmation, and multi-request mutation occupy substantial page logic. | Remove from MVP unless customer evidence shows more than ~10 status changes per day. Keep single-record actions and add bulk later with a real batch endpoint. |
| P1 | Bulk mutation sends one PATCH per appointment and can partially succeed. | `appointments/page.tsx:333-347` uses `Promise.allSettled`. | If bulk is retained, implement one atomic or explicitly partial batch API with a result summary and idempotency. |
| P1 | Tab counts ignore active filters. | Scope counts are returned separately for the whole business while search/service/status filters can be active. | Either recalculate filtered counts or hide counts whenever filters are active. |
| P1 | “Booked by” takes a full column though nearly all MVP bookings come from the AI. | Product brief has no manual booking workflow; table reserves a column for source. | Remove the column until manual creation exists. Show source only when it differs from the default. |
| P2 | “Issue / address” combines two unrelated fallback values. | The row shows issue, otherwise address. Users cannot predict what the column means. | Prefer “Job details”: service + short issue. Put address under customer or show city/ZIP consistently. |
| P2 | Action behavior is duplicated across Home, list, and detail. | Three different surfaces can change appointment status. | Use list actions for a single primary transition if needed; keep all final actions and undo on detail. |
| P2 | The empty state is generic and has no recovery action. | “No appointments here” only explains future appearance. | For Today: show next appointment. For Upcoming: link to Availability. For filtered views: clear filters. |

### 5.4 Availability

| Priority | Gap | Evidence | Correction |
|---|---|---|---|
| P1 | Availability is the most over-engineered client screen. | `availability/page.tsx` is 931 lines with week/agenda views, selection mode, bulk close/reopen, add dialog, repeating preview, detail editing, capacity, and delete flow. | Define one primary model: weekly working availability with date exceptions. Make this the default screen. |
| P1 | Two views solve the same low-volume scan task. | Week and Agenda render the same slots differently. | Keep Agenda on small screens and a simple week grid on desktop through responsive CSS—not a user-facing mode switch. |
| P1 | Capacity is an advanced staffing concept presented as a basic field. | Add, repeat, and detail flows all expose capacity 1–20. | Default to 1 and hide it under Advanced. **Validate** whether clients genuinely book multiple concurrent technicians through one slot. |
| P1 | Bulk slot selection is premature. | Select mode plus close/reopen performs multiple independent PATCH requests. | Remove it for MVP. Closing a day or recurring rule is a more natural bulk operation than selecting generated slots. |
| P1 | The repeating flow materializes many slots and requires a preview inventory. | Repeating dialog asks weekdays, hours, slot length, capacity, weeks ahead, then lists every generated slot and conflict. | Prefer persistent weekly rules plus exceptions. If the data model cannot change now, present a summary (“Mon–Fri, 8–6, next 4 weeks; 37 times”) and show conflicts only when present. |
| P1 | “Slot length defaults to shortest active service” couples two concepts opaquely. | `availability/page.tsx:610-765`. A two-hour window and a two-hour service are not necessarily the same business rule. | Ask for appointment duration in Setup, or derive duration per service during booking. Do not make users reason about generated slots unless required by the booking engine. |
| P1 | Health repeats three related statistics. | Next open time, open slots, and days without availability are all shown even when healthy. | Show one calm sentence when healthy; show one action-oriented warning when coverage is low. |
| P1 | Delete versus close is safe but cognitively heavy. | Detail dialog exposes capacity, close/reopen, delete rules, and explanatory copy. | Keep the safety invariant. Use “Remove opening” only for empty future slots and “Stop new bookings” for occupied slots; determine the allowed action automatically. |
| P2 | The screen fetches Services silently for one derived default. | Failed service loading is swallowed at line 56. | Remove the dependency if capacity/duration are hidden. Otherwise return the required configuration with the availability payload and show errors. |
| P2 | The client constructs padded UTC query bounds and filters local dates afterward. | Lines 66–81 fetch extra days to compensate for timezone conversion. | Accept business-local week dates at the API boundary; let the server produce exact UTC bounds. |

### 5.5 Calls and call detail

| Priority | Gap | Why it matters | Correction |
|---|---|---|---|
| P0 | Filters are not shareable and do not honor alert URLs. | A user cannot reliably open “calls that could not book.” | Bind filter state to `useSearchParams`; server-filter every outcome including processing. |
| P1 | Raw outcomes reflect system taxonomy more than owner decisions. | Information only, disconnected, safety redirect, no available slot, unsupported area, and booking failed are shown as peer outcomes. | Group the default view into Booked, Answered—no booking, Needs review, Processing. Preserve raw reason on detail. |
| P1 | The list omits the most useful context: what the caller wanted. | Columns are caller, started, duration, outcome. | Add a one-line summary or service intent. Duration is secondary and can move under time. |
| P1 | “Processing” is used for both in-progress calls and ended calls missing analysis in different parts of the code. | Overview uses `ended_at` for `processing`; backend also tracks pending summaries/delayed details. | Define distinct states: In call, Finishing details, Ready, Needs review. |
| P2 | Call detail shows provider-level “end reason” to business users. | Many provider reasons are technical and `titleCase` does not make them actionable. | Map common reasons to plain language and place raw integration values in a diagnostic disclosure. |
| P2 | Transcript is always expanded. | Long transcripts push the booked appointment and summary context apart. | Keep Summary and booked appointment first; collapse transcript by default after a reasonable length. |

### 5.6 Customers, Services, and Settings

| Priority | Gap | Evidence | Correction |
|---|---|---|---|
| P1 | Customer pages poll every five seconds even though records rarely change while viewed. | Both Customers routes use `usePolling(..., 5000)`. | Fetch on navigation, search, and after an explicit mutation. |
| P1 | Customer list is a database view, not a clear workflow. | Name, phone, address, since; there is no action, segment, or meaningful last activity. | Remove from primary IA. If retained, show last appointment and allow a direct call; otherwise rely on linked customer context. |
| P1 | Services exposes a slug field to clients. | `services/page.tsx:85-91` asks for `lowercase_with_underscores`; cards display the slug. | Generate slug server-side. Never show it outside diagnostics. |
| P1 | Services can be created and activated but not edited. | The UI supports only create and toggle. | Provide simple edit if this is client-managed; otherwise seed services and make Setup read-only for the demo. Half-management is more confusing than either option. |
| P1 | Settings does not expose all configuration that affects booking. | Business working hours/timezone affect availability, but the page edits only name, phone, ZIPs, assistant name, and greeting. | Make Setup coherent: Business (phone, timezone, service area, hours), Services, Assistant. Do not split interdependent settings across unrelated flows. |
| P0 | Missing voice sync state is displayed as “Synced.” | `settings/page.tsx:69` defaults a missing status to `synced`. | Default to “Not connected” or “Status unavailable.” Only show Synced after a positive backend state. |
| P2 | “Changes are pushed to the live Vapi assistant” leaks vendor implementation. | Settings helper text names Vapi. | Say “Changes apply to the live receptionist.” Keep provider names in diagnostics. |
| P2 | Service-area ZIP entry is a comma-separated textarea. | Easy to create whitespace/validation errors; no count or validation feedback. | Use tokenized ZIP inputs with inline validation, or keep seeded/read-only for the MVP. |

### 5.7 System and implementation complexity

| Priority | Gap | Evidence | Correction |
|---|---|---|---|
| P0 | The Overview query repeats daily database work. | `dashboard_service.py:256-271` queries today once, then queries it again inside the seven-day loop. `_day_counts` performs call iteration plus two counts per day. | Replace per-day loops with one aggregation per collection using business-local boundaries and `$dateTrunc`/timezone, or one bounded fetch plus server grouping for MVP-sized data. |
| P1 | Availability health is computed twice in one Overview request and not rendered by Overview. | `_attention_items` computes health; `overview` computes it again at line 332; frontend only reads attention. | Compute once, pass it into attention construction, and omit unused response data. |
| P1 | Legacy summary and activity endpoints remain beside the replacement overview endpoint. | `backend/app/api/dashboard.py` labels activity legacy; no frontend references it. | Confirm no external consumer, deprecate, then remove service code/tests/types. |
| P1 | Universal five-second polling creates unnecessary requests and UI state. | Overview, Appointments, Availability, Calls, both detail pages, Customers, and Services poll at 5 seconds. | Policy: Overview/Calls 15–30 seconds while visible; Appointments 30–60 seconds; detail pages only while processing; Availability after mutations/focus; Setup/Services/Customers no interval polling. |
| P1 | Polling can overlap requests. | `setInterval` calls `refresh` regardless of whether the previous request finished. | Use recursive timeout after completion or guard with an in-flight ref/AbortController. |
| P1 | Cache updates and polling reset local pagination/selection state repeatedly. | Several fetchers call `setOlder([])` and reset selection every five seconds. | Do not poll paginated management lists, or merge updates without destroying user state. |
| P1 | Large page files mix data access, business rules, rendering, dialogs, and mutation orchestration. | Availability 931 lines; Appointments 656; Overview 441. | First delete low-value features. Then extract focused modules: query state, list/table, dialog/form, and mutations. Do not merely split 931 lines into many files without reducing behavior. |
| P2 | Auth is checked entirely after the dashboard client renders. | `dashboard/layout.tsx` calls `/auth/me` in `useEffect`, producing a skeleton and extra client round-trip on every hard load. | If architecture permits, validate the session in server middleware/layout and hydrate business identity once. |
| P2 | Desktop list tables are not consistently adapted for mobile. | Appointments has mobile cards; Calls and Customers rely on horizontal table scrolling. | Use a shared responsive record-list pattern for Calls/Appointments. Customer list can disappear from primary scope. |

## 6. What is genuinely valuable and should not be removed

Simplification must preserve trust. Keep these behaviors even if their UI is made quieter:

- Business-timezone calculation and visible timezone near scheduling.
- Exact, documented metric definitions.
- Clear processing/delayed states for incomplete call data.
- Needs-attention items for booking failure, missing call details, and no availability.
- Cancellation confirmation and the explanation that the opening becomes available again.
- Safe distinction between stopping new bookings and cancelling existing appointments.
- Status history and ability to undo completion/no-show where safe.
- Accessible text labels in addition to status color.
- Call summary, transcript, and appointment linkage as proof of what the receptionist did.

## 7. Proposed Home experience

### Desktop hierarchy

```text
Good morning — here is what your AI receptionist delivered
Last 7 days  [Today] [7 days] [30 days]                       [Updated quietly]

8 calls handled      5 appointments booked      63% booked
                     “5 of 8 completed calls”

[ Needs attention — only when actionable ]
1 caller could not book because no times were open.  Review

Next appointments                                      View all
10:00 AM  Maria Lopez  AC repair  Confirmed
1:00 PM   Sam Reed     Maintenance Confirmed

Latest call outcomes                                   View calls
Booked · Maria Lopez · AC repair · 12 min ago
No booking · Outside service area · 43 min ago

[ View 7-day trend ▾ ]
```

### Rules

- When Today is zero but the last seven days contain activity, say: “No calls yet today. In the last 7 days, 5 appointments were booked.”
- When no history exists, switch from analytics to onboarding: confirm phone connection, services, area, and availability.
- Do not show a zero-filled status visualization.
- Do not claim revenue or dollars saved; the current system has no trusted job value.
- Use “appointments booked” rather than “jobs won” unless the business explicitly treats every booking as won work.

## 8. Proposed navigation and page ownership

| Destination | Owns | Does not own |
|---|---|---|
| Home | value proof, actionable exceptions, next appointments, latest outcomes | status mutation, bulk work, full analytics |
| Appointments | today/upcoming/history, visit status, customer/job context | availability configuration |
| Calls | outcomes, intent/summary, transcript, processing/retry | appointment status management |
| Availability | weekly bookable schedule and exceptions | service catalog, customer records |
| Setup | business, service area/hours/timezone, services, assistant greeting/status | live operational feeds |

Customer detail remains reachable contextually from an appointment or call, but is not a primary destination.

## 9. Delivery plan

### Phase 0 — repair trust before visual changes (P0)

1. Make Calls and Appointments filters URL-driven and server-backed.
2. Fix every Overview drill-down so its destination matches the clicked metric and period.
3. Convert appointment date filters with the business timezone on the server.
4. Separate In call, Finishing details, Ready, and Needs review states.
5. Change missing voice sync status from Synced to Unknown/Not connected.
6. Add tests for filter deep links, pagination, business-day boundaries, and KPI/detail reconciliation.

**Exit condition:** every number and alert can be clicked into a matching record set; no empty state is produced by client-side filtering of a partial page.

### Phase 1 — make value obvious

1. Add a period selector and default Home to Last 7 days.
2. Replace four KPI cards with three value metrics and one plain-language outcome sentence.
3. Move Needs attention and Next appointments above trends.
4. Remove appointment mutation controls and the status panel from Home.
5. Replace the default chart with a compact CSS trend or collapsed trend table; remove Recharts if unused.
6. Add meaningful zero/onboarding states.

**Exit condition:** in a five-second test, a new viewer can correctly answer how many calls were handled, how many appointments were booked, and what needs attention.

### Phase 2 — simplify daily workflows

1. Reduce appointment tabs to Today, Upcoming, History.
2. Hide advanced filters behind one control; remove bulk actions unless usage data justifies them.
3. Simplify Calls outcomes into owner-facing groups while retaining raw detail.
4. Remove Customers from primary navigation.
5. Consolidate Business, Services, and Assistant into Setup; generate slugs internally.
6. Remove healthy-state refresh noise from all page headers.

**Exit condition:** each primary page has one obvious job and no more than one dominant action.

### Phase 3 — simplify availability

1. Validate whether concurrent capacity and per-slot bulk editing are real client needs.
2. Default to weekly rules plus exceptions; hide capacity under Advanced or fix it at one.
3. Use responsive layout instead of a Week/Agenda mode toggle.
4. Replace exhaustive repeating-slot preview with a concise summary and conflict-only details.
5. Preserve close-versus-cancel safety in simpler language.

**Exit condition:** a new owner can define normal bookable hours and close one date without training.

### Phase 4 — remove implementation waste

1. Aggregate Overview periods in bounded queries rather than per-day queries.
2. Compute availability health once per request and return only rendered data.
3. Adopt page-specific refresh policies and prevent overlapping polls.
4. Remove confirmed-dead legacy endpoints.
5. Split remaining large pages after feature deletion, not before.
6. Consider server-side session validation to remove the hard-load auth skeleton.

**Exit condition:** Home uses a small, predictable number of database operations and configuration pages perform no background polling.

## 10. Implementation backlog with acceptance criteria

| ID | Priority | Story | Acceptance criteria |
|---|---|---|---|
| VAL-01 | P0 | Period-consistent Home metrics | All headline metrics share a visible period; today/7d/30d values reconcile with detail queries. |
| VAL-02 | P0 | Reliable drill-down | Clicking any KPI/alert opens a URL-backed filtered list with the same count and business-local boundaries. |
| VAL-03 | P0 | Server-side Calls processing filter | Filter works across all pages of data; empty state is accurate; URL can be shared/refreshed. |
| VAL-04 | P0 | Business-local appointment ranges | Chicago day filters include the correct records on normal and DST-transition dates. |
| VAL-05 | P0 | Honest integration status | Missing/unknown assistant sync state is never presented as Synced. |
| VAL-06 | P1 | Value-led Home | First viewport contains outcome sentence, three metrics, attention, and at least the beginning of Next appointments at 1440 × 900. |
| VAL-07 | P1 | Remove Home mutations/status widget | Home has no appointment PATCH logic, cancellation dialog, or zero-filled status panel. |
| VAL-08 | P1 | Lighter trend | No Recharts dependency if the compact trend meets requirements; accessible exact values remain available. |
| OPS-01 | P1 | Focused Appointments | Today/Upcoming/History only; advanced filters disclosed; source column removed when redundant. |
| OPS-02 | P1 | Owner-facing Calls | Default list includes intent/summary and four outcome groups; raw outcome retained on detail. |
| OPS-03 | P1 | Coherent Setup | Business, hours/timezone/area, services, and assistant are discoverable under one area; no vendor/slug language. |
| OPS-04 | P1 | Simple Availability | Weekly schedule and exceptions are primary; advanced capacity hidden or removed based on validation. |
| SYS-01 | P1 | Polling policy | No interval polling on Customers, Services, Setup, or stable detail pages; no overlapping requests. |
| SYS-02 | P1 | Efficient Overview API | Today is not queried twice; health is computed once; query count does not grow linearly with requested days. |
| SYS-03 | P2 | Responsive record lists | Calls and Appointments are usable at 375 px without horizontal scrolling. |

## 11. Measurement plan

Do not judge the redesign only by visual preference. Instrument or observe:

- **Five-second comprehension:** percentage of test users who can state calls handled, appointments booked, period, and next required action.
- **Time to proof:** time from landing to opening a booked call and its appointment.
- **Time to operation:** time to find today's next appointment.
- **Availability success:** time and errors while setting normal hours and closing one date.
- **Filter trust:** mismatch rate between KPI/alert totals and destination result counts; target zero.
- **Background load:** requests per active dashboard minute and Overview database operations.
- **Feature evidence:** actual use of bulk appointment actions, capacity >1, view toggle, customer list, and detailed trend. Remove or defer features with no demonstrated use.

## 12. Decisions that require product confirmation

1. Is a “booking” the core success event, or does the client care more about qualified leads even when no slot is available?
2. Should outside-area and information-only calls count in the headline booking-rate denominator? The formula must remain visible and stable.
3. Can one availability slot support multiple technicians? If not, remove capacity entirely.
4. Do administrators create/edit services, or should services be configured during onboarding?
5. Is customer management a real job, or only context inside calls and appointments?
6. What is the expected daily appointment volume? Bulk actions should be based on volume, not anticipation.
7. Is “Last 7 days” the best demo/default window, or should it be “Since launch” until enough history exists?

## 13. Recommended cut line

For the next iteration, implement only Phase 0 and Phase 1. They deliver the largest client-visible improvement with the least product risk. Defer the availability data-model change until the capacity and recurring-schedule assumptions are validated. Do not spend time polishing the current chart, status bars, bulk actions, or customer directory before the value hierarchy and drill-down trust are fixed.

