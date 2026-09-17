# AI Voice Agent — Product Brief

## Target user

An HVAC business owner evaluating whether an AI receptionist can answer inbound calls and turn qualified requests into booked appointments.

## Problem

Small HVAC businesses can miss calls and lose leads when nobody is available to answer. The demo must make the value obvious in one short interaction.

## Outcome

A caller can request AC repair, heating repair, maintenance, or a replacement estimate; the assistant checks the service area and real availability; the caller confirms a slot; and the owner sees the appointment, call, transcript, and summary in the dashboard.

## Demo constraints

- One fictional business: CoolAir Heating & Cooling
- One admin login stored in MongoDB
- No Clerk or external authentication provider
- No audio recording by default
- No emergency dispatch, diagnosis, pricing, human transfer, or CRM/calendar integration
- Polling is acceptable for dashboard updates

## Initial slice

Build and verify the demo booking slice first:

1. Admin can sign in.
2. Seeded business and availability load from MongoDB.
3. Admin can view upcoming appointments and calls.
4. The backend exposes validated booking and Vapi integration contracts.
5. Vapi can later be connected without changing the booking domain model.

## Success signal

The complete phone-call-to-dashboard flow passes twice consecutively, with no false booking confirmations, no duplicate appointment from retries, and no overbooking of a one-capacity slot.
