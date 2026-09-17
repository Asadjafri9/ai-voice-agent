# Release Checklist

## Local

- [x] Backend starts with documented environment variables.
- [x] Frontend starts and reaches the login screen.
- [x] MongoDB health check succeeds.
- [x] Seed command is safe to run twice.
- [x] Demo admin login succeeds with a hashed password.
- [x] Invalid login does not reveal whether an email exists.
- [x] Booking transaction and duplicate retry tests pass.
- [x] Vapi signature rejection tests pass.

## Demo environment

- [x] Production frontend deployed (Vercel, `ai-voice-agent` project).
- [x] Backend deployed to always-on Railway service.
- [x] MongoDB IP access and database user are configured.
- [x] Vapi saved assistant, tools, number, and HMAC credential are configured.
- [x] Audio recording is disabled by default (`recordingEnabled: false`).
- [x] Seeded availability covers the demo date (55 slots, next 30 days).
- [x] Demo reset procedure documented (`scripts/reset_demo.py --confirm`).

## Acceptance (live call scenarios — run after Vapi provisioning)

- [ ] AC repair booking works twice consecutively.
- [ ] Maintenance booking works.
- [ ] Replacement estimate does not invent pricing.
- [ ] FAQ returns correct business hours.
- [ ] Unsupported ZIP creates no appointment.
- [ ] Full slot returns a fresh alternative.
- [ ] Caller refusal creates no appointment.
- [ ] Safety redirect creates no appointment.
- [ ] Call, transcript, summary, and appointment appear in the dashboard.

## Demo rehearsal procedure

1. `cd backend && .venv/bin/python -m scripts.reset_demo --confirm` to clear
   previous calls/appointments/customers and restore slot counts.
2. Sign in to the dashboard and confirm zeroed metrics.
3. Call the Vapi number; complete a booking flow end to end.
4. Watch the Calls page and Overview update within ~5 seconds.
5. Verify appointment details, transcript, and summary on the call detail page.
6. Repeat once more — the second run must also pass for demo sign-off.
