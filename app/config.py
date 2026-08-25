from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Vera Merchant AI"
    app_version: str = "1.0.0"
    database_url: str = "sqlite:///./data/vera.db"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: float = 6.0
    admin_username: str = "admin"
    admin_password: str = "change-me"
    session_secret: str = Field(default="dev-only-change-this-session-secret", min_length=16)
    session_secure: bool = False
    data_retention_hours: int = 24
    seed_demo_data: bool = False
    team_name: str = "Vera AI Team"
    team_members: str = ""
    contact_email: str = ""
    request_limit_per_second: int = 10
    frontend_dist: Path = Path("frontend/dist")

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
