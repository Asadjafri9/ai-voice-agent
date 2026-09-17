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

## Test status

41/41 backend tests passing (unit + Atlas integration + API-level), including
booking consistency, idempotency, concurrent-slot contention, cancellation
decrement-once, tenant isolation, and signed Vapi envelopes.

## Deployment status

- Frontend: deployed to Vercel (`ai-voice-agent` project).
- Backend: deployed to Railway (Dockerfile build) at `ai-voice-agent-api-production-72cf.up.railway.app`.
- Vapi: fully provisioned — credential, 4 tools, structured output, assistant, phone number.
- Production smoke: 13/13; signed tool-call verified end-to-end with real tenant resolution.
