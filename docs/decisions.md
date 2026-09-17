# Architecture Decisions

## Authentication

Use a deliberately minimal demo authentication system. Store one admin record in MongoDB with an Argon2id password hash and store hashed opaque session tokens in a `sessions` collection. Issue a short-lived HTTP-only cookie. Do not store plaintext passwords. Defer social login, password reset, organizations, and complex roles.

## Database

Use MongoDB Atlas through the backend. Store UTC timestamps and format them using the business IANA timezone. Use a transaction for booking because slot capacity and appointment creation must remain consistent.

## Voice integration

Use Vapi custom function tools and one authenticated Vapi server endpoint for tool calls and lifecycle events. Resolve the business from trusted Vapi call metadata, not from model-generated arguments.

## Realtime updates

Use five-second polling for the MVP. SSE is deferred until after the vertical demo flow is stable.

## Safety

Emergency dispatch is out of scope, but fire, smoke, gas odor, carbon-monoxide alarm, sparks, and immediate danger require a safety redirect and must not create an appointment.

## Scope control

Prefer a complete narrow vertical slice over partially implemented CRM, calendar, technician, billing, or analytics features.

## Provider payload normalization

Vapi lifecycle data is normalized once at the boundary (`VapiServerMessage`): status, timestamps, end reason, transcript/messages, and structured output are read from both message-level and call-level payload positions, and structured outputs are unwrapped from `{name, result}`. Downstream services never inspect raw provider dictionaries, and transcripts are not logged.

## Webhook durability

Integration events are claimed with a `received` state and only marked `processed` after the related call write succeeds. Lifecycle persistence failures return retryable 5xx responses so Vapi redelivers; tool calls always return 200 with structured results. Processing is idempotent by business, call ID, event type, and provider timestamp.

## Business-timezone availability

Administrators enter availability in the business's local date and time, which the backend combines with the IANA timezone to produce UTC instants. The browser's timezone is never consulted for slot times. Availability uses open/full/closed states; closing a slot stops new bookings without touching existing appointments, and only empty future slots can be deleted.

## Booked metrics

"Booked" counts appointments by creation time regardless of current status — completing or cancelling a visit must not silently change a historical booked number. Status changes write transition timestamps and a history trail.
