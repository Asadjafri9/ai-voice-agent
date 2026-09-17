from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    api_base_url: str = "http://localhost:8000"
    api_prefix: str = "/api/v1"
    frontend_origins: str = "http://localhost:3000"

    mongodb_uri: str = ""
    mongodb_database: str = "ai_voice_agent"

    auth_cookie_name: str = "ai_voice_session"
    auth_session_ttl_hours: int = 24
    demo_admin_email: str = "owner@example.com"
    demo_admin_password: str = ""

    vapi_api_key: str = ""
    vapi_hmac_secret: str = ""
    vapi_signature_header: str = "x-vapi-signature"
    vapi_timestamp_header: str = "x-vapi-timestamp"
    vapi_max_timestamp_skew_seconds: int = 300

    log_level: str = "INFO"
    transcript_retention_days: int = 30
    max_request_body_bytes: int = 262_144

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
