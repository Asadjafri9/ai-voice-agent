# Release Checklist

## Local

- [ ] Backend starts with documented environment variables.
- [ ] Frontend starts and reaches the login screen.
- [ ] MongoDB health check succeeds.
- [ ] Seed command is safe to run twice.
- [ ] Demo admin login succeeds with a hashed password.
- [ ] Invalid login does not reveal whether an email exists.
- [ ] Booking transaction and duplicate retry tests pass.
- [ ] Vapi signature rejection tests pass.

## Demo environment

- [ ] Production frontend and backend origins are configured.
- [ ] Backend is always-on during demonstrations.
- [ ] MongoDB IP access and database user are configured.
- [ ] Vapi saved assistant, tools, number, and HMAC credential are configured.
- [ ] Audio recording is disabled unless approved consent wording is configured.
- [ ] Seeded availability covers the demo date.
- [ ] Demo reset procedure is documented.

## Acceptance

- [ ] AC repair booking works twice consecutively.
- [ ] Maintenance booking works.
- [ ] Replacement estimate does not invent pricing.
- [ ] FAQ returns correct business hours.
- [ ] Unsupported ZIP creates no appointment.
- [ ] Full slot returns a fresh alternative.
- [ ] Caller refusal creates no appointment.
- [ ] Safety redirect creates no appointment.
- [ ] Call, transcript, summary, and appointment appear in the dashboard.
