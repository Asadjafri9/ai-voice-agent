from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class SlotCreateRequest(BaseModel):
    """Create one slot either from business-local fields (date + times, always
    interpreted in the business timezone) or offset-aware instants. The admin's
    browser timezone is never consulted."""

    date: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    capacity: int = Field(default=1, ge=1, le=20)
    allow_outside_hours: bool = False

    @model_validator(mode="after")
    def check_window(self):
        if self.date:
            if not self.start_time or not self.end_time:
                raise ValueError("start_time and end_time are required with date")
            if self.end_time <= self.start_time:
                raise ValueError("end_time must be after start_time")
            return self
        if self.start_at is None or self.end_at is None:
            raise ValueError("Provide date/start_time/end_time or start_at/end_at")
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class SlotPatchRequest(BaseModel):
    enabled: bool | None = None
    capacity: int | None = Field(default=None, ge=1, le=20)


class RepeatingScheduleRequest(BaseModel):
    """Repeating weekly schedule: which weekdays, which working window, how
    long each slot runs, and how far ahead to generate. Business-local times."""

    weekdays: list[str] = Field(min_length=1)
    start_time: str
    end_time: str
    slot_minutes: int | None = Field(default=None, ge=15, le=480)
    capacity: int = Field(default=1, ge=1, le=20)
    weeks: int = Field(default=4, ge=1, le=12)

    @model_validator(mode="after")
    def check(self):
        valid = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
        self.weekdays = [day.lower()[:3] for day in self.weekdays]
        if any(day not in valid for day in self.weekdays):
            raise ValueError("weekdays must be like mon, tue, wed…")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self
