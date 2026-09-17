from pydantic import BaseModel, Field, field_validator


class AppointmentStatusRequest(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        allowed = {"confirmed", "cancelled", "completed", "no_show"}
        if value not in allowed:
            raise ValueError(f"Status must be one of {sorted(allowed)}")
        return value
