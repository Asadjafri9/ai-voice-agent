from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    mongodb_uri: str = "mongodb://localhost:27017/?replicaSet=rs0&directConnection=true"
    mongodb_database: str = "ai_voice_agent"
    frontend_origins: str = "http://localhost:3000"
    auth_cookie_name: str = "ai_voice_session"
    auth_session_ttl_hours: int = 24
    demo_admin_email: str = "admin@example.com"
    demo_admin_password: str = "change-me-locally"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
