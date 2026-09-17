from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class SlotCreateRequest(BaseModel):
    start_at: datetime
    end_at: datetime
    capacity: int = Field(default=1, ge=1, le=20)

    @model_validator(mode="after")
    def check_window(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class SlotPatchRequest(BaseModel):
    enabled: bool | None = None
    capacity: int | None = Field(default=None, ge=1, le=20)
