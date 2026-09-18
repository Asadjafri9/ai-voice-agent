from pydantic import BaseModel, EmailStr, Field, field_validator


class BusinessPatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    service_zip_codes: list[str] | None = None
    working_hours: dict | None = None
    faq: list[str] | None = None

    @field_validator("service_zip_codes")
    @classmethod
    def validate_zips(cls, value):
        if value is None:
            return value
        for zip_code in value:
            if not (isinstance(zip_code, str) and zip_code.isdigit() and len(zip_code) == 5):
                raise ValueError("Service ZIP codes must be five digits")
        return value


class VoicePatchRequest(BaseModel):
    assistant_name: str | None = Field(default=None, min_length=1, max_length=60)
    greeting: str | None = Field(default=None, min_length=1, max_length=600)
