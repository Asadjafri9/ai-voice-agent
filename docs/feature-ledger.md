# Feature Ledger

| Feature | Priority | Status | Acceptance evidence |
|---|---:|---|---|
| Project scaffold | P0 | In progress | Frontend/backend start locally |
| MongoDB connection and seed | P0 | Planned | Seed is idempotent and health check passes |
| Demo admin login | P0 | Planned | Valid login works; invalid login rejected; password is hashed |
| Business-scoped data access | P0 | Planned | Cross-business access tests return 403/404 |
| Transactional appointment booking | P0 | Planned | Concurrent last-slot test allows one booking |
| Availability management | P0 | Planned | Admin can create/update future slots |
| Appointments dashboard | P0 | Planned | New appointment appears after refresh/poll |
| Calls and transcript view | P1 | Planned | End-of-call report creates one call record |
| Vapi tool endpoint | P1 | Planned | Signed tool call returns provider-shaped result |
| Vapi phone number | P1 | Blocked on account setup | Live inbound call reaches assistant |
| Structured call summary | P1 | Planned | Summary is stored or shown as processing |
| Services management | P1 | Planned | Admin can enable/disable supported services |
| Customers page | P2 | Planned | Customer history is viewable |
| SSE realtime | P2 | Deferred | Only after polling and core flow are stable |
| Clerk authentication | P3 | Rejected | Replaced by demo DB-backed login |
