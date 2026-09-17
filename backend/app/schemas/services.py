import re

from pydantic import BaseModel, Field, field_validator

SLUG_RE = re.compile(r"^[a-z0-9_]+$")


class ServiceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=300)
    duration_minutes: int = Field(default=120, ge=15, le=480)
    active: bool = True

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        if not SLUG_RE.match(value):
            raise ValueError("Slug must be lowercase letters, numbers, and underscores")
        return value


class ServicePatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    active: bool | None = None
