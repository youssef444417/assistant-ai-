"""
Application configuration loaded from environment variables and .env file.

Uses pydantic-settings so values are validated at startup and typos in
env var names fail fast instead of silently using defaults.
"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the FastAPI application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Display name used in logs and API metadata.
    APP_NAME: str = "AI Technical Offer Generator API"

    # When True, enables verbose error responses (disable in production).
    DEBUG: bool = False

    # Origins allowed to call this API from a browser (React dev server by default).
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # SQLite connection string. The file is created automatically on first startup.
    # Example: sqlite:///./data/app.db  (file at backend/data/app.db)
    DATABASE_URL: str = "sqlite:///./data/app.db"

    # Directory where uploaded files are stored (relative to backend/).
    UPLOAD_DIR: str = "storage/uploads"

    # Maximum allowed upload size in megabytes.
    MAX_UPLOAD_SIZE_MB: int = 20

    # OpenRouter configuration — key is required when calling generate_technical_offer().
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "google/gemma-3-27b-it"
    OPENROUTER_TIMEOUT_SECONDS: int = 120

    # JWT authentication
    JWT_SECRET_KEY: str = "change-me-in-production-use-a-long-random-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # Default bootstrap administrator (seed via `npm run seed` or startup)
    DEFAULT_ADMIN_EMAIL: str = "admin@prologic.com"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@12345"
    DEFAULT_ADMIN_FULL_NAME: str = "System Administrator"

    # Disable auth for automated tests (never enable in production)
    AUTH_DISABLED: bool = False
    AUTH_DISABLED_USER_ID: str = ""

    @property
    def effective_openrouter_model(self) -> str:
        return self.OPENROUTER_MODEL.strip() or "google/gemma-3-27b-it"

    @property
    def max_upload_size_bytes(self) -> int:
        """Convert the configured megabyte limit to bytes for size checks."""
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """
        Accept CORS origins as a JSON list or a comma-separated string
        so .env files stay simple: CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    lru_cache ensures we read and parse the environment only once per process,
    which is the recommended pattern for FastAPI dependency injection.
    """
    return Settings()
