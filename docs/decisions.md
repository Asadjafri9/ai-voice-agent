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
