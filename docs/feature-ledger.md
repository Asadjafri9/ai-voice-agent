# Feature Ledger

| Feature | Priority | Status | Acceptance evidence |
|---|---:|---|---|
| Project scaffold | P0 | Done | Frontend builds; backend starts; CI green |
| MongoDB connection and seed | P0 | Done | `scripts/seed.py` idempotent; 4 services, 55 slots, admin seeded; health/ready passes |
| Demo admin login | P0 | Done | Argon2id hash, opaque cookie session, generic failure message; API tests pass |
| Business-scoped data access | P0 | Done | Tenant isolation API test passes |
| Transactional appointment booking | P0 | Done | Atlas integration tests: booking, idempotent retry, concurrent last-slot, rollback |
| Availability management | P0 | Done | Admin create/patch slots; UI card grid with enable/disable |
| Appointments dashboard | P0 | Done | List/detail/status transitions; appears within 5s poll |
| Calls and transcript view | P1 | Done | End-of-call report upserts one call; transcript/messages rendered safely |
| Vapi tool endpoint | P1 | Done | Signed envelopes verified; tools return provider-shaped results |
| Vapi phone number | P1 | Done | +1 661 463-3323 provisioned, assistant + 4 tools + structured output + HMAC credential wired to production |
| Structured call summary | P1 | Done | Structured-output extraction + reconciliation fetch; pending state shown |
| Services management | P1 | Done | Create/activate/deactivate in UI and API |
| Customers page | P2 | Done | List/search/detail with appointment history |
| Overview trend chart | P2 | Done | 7-day calls bar chart (Recharts) |
| SSE realtime | P2 | Deferred | 5-second polling implemented instead |
| Clerk authentication | P3 | Rejected | Replaced by demo DB-backed login |
| Vapi lifecycle normalization | P0 | Done | `VapiServerMessage` reads message-level + call-level status/timestamps/endReason, unwraps `{name, result}` structured output; unit fixtures cover both payload shapes |
| Durable webhook processing | P0 | Done | `integration_events` received/processed split; lifecycle failures return retryable 5xx and are re-claimable; tool calls still return 200 |
| Call reconciliation service | P0 | Done | `reconcile_service` hydrates incomplete calls from Vapi by ID; startup + periodic 24h sweep; manual `POST /calls/{id}/resync`; delayed UI offers Retry sync |
| Dashboard overview endpoint | P0 | Done | `GET /dashboard/overview` returns business-timezone-aware today metrics, booking rate, trend, status counts, attention items, schedule, recent calls — replaces 3 client requests |
| Booked count by created_at | P0 | Done | Booked metric counts appointments by `created_at` regardless of current status; completing a visit no longer decrements booked; regression test added |
| Appointment transitions | P0 | Done | `status_history` + `confirmed_at`/`completed_at`/`cancelled_at`/`no_show_at` timestamps on insert and transitions |
| Business-timezone availability | P0 | Done | Slots created from business-local date/time (never browser tz); overlap + working-hours + duration validation; open/full/closed states; close/reopen/delete-empty; idempotent repeating schedule with preview |
| Appointments workspace | P0 | Done | Scoped tabs with counts (upcoming/today/past/all), phone-digit-tolerant search, date grouping, quick actions with confirm, bulk review, operational detail layout |
| Availability workspace | P1 | Done | Health summary (next open, 7-day slots, empty days, low-coverage warning), week + agenda views, tz-explicit add drawer with preview sentence, repeating flow, slot detail close/reopen/delete, bulk close/reopen |
| Overview page redesign | P1 | Done | KPI cards (calls, booked, rate, completed), no-animation trend chart, appointment status bars, attention strip, today's schedule, recent calls |
| Calls page polish | P1 | Done | Plain-language outcome filters incl. Processing; live processing row; consistent final outcome; delayed notice + retry sync |

## Test status

57/57 backend tests passing (unit + Atlas integration + API-level), including
booking consistency, idempotency, concurrent-slot contention, cancellation
decrement-once, tenant isolation, signed Vapi envelopes, Vapi payload
normalization, booked-count-after-completion, transition timestamps,
business-timezone availability validation, and the overview endpoint contract.

## Deployment status

- Frontend: deployed to Vercel (`ai-voice-agent` project).
- Backend: deployed to Railway (Dockerfile build) at `ai-voice-agent-api-production-72cf.up.railway.app`.
- Vapi: fully provisioned — credential, 4 tools, structured output, assistant, phone number.
- Production smoke: 13/13; signed tool-call verified end-to-end with real tenant resolution.
