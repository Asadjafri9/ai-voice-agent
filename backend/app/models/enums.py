"""Shared enumerations for calls and appointments."""

CALL_OUTCOMES = {
    "appointment_booked",
    "information_only",
    "unsupported_service_area",
    "no_available_slot",
    "caller_disconnected",
    "booking_failed",
    "safety_redirect",
    "unknown",
}

APPOINTMENT_STATUSES = {"confirmed", "cancelled", "completed", "no_show"}

SAFETY_KEYWORDS = (
    "fire",
    "smoke",
    "gas smell",
    "smell gas",
    "gas odor",
    "carbon monoxide",
    "co alarm",
    "sparks",
    "sparking",
    "burning smell",
    "electrical burning",
    "immediate danger",
    "emergency",
)
