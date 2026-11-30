from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DEFAULT_SECRET_KEY = "dev-only-insecure-secret-change-before-production"
_INSECURE_PLACEHOLDER_SECRETS = {
    DEV_DEFAULT_SECRET_KEY,
    "replace-with-a-long-random-secret-in-production",
}
_NON_PROD_ENVS = {"development", "dev", "test", "testing", "local"}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Adaptive AI Dashboard API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: str = DEV_DEFAULT_SECRET_KEY
    token_encryption_key: str = ""
    session_ttl_seconds: int = 60 * 60 * 24 * 7  # 7 days
    signed_url_ttl_seconds: int = 300  # 5 minutes
    cookie_name: str = "aad_session"
    cookie_secure: bool = False

    # Persistence & Storage
    database_url: str = "sqlite:///./.data/app.db"
    storage_dir: str = "./.data/storage"

    # Background Job Queue
    job_queue_backend: Literal["local", "redis"] = "redis"
    redis_url: str = "redis://localhost:6379/0"
    redis_queue_key: str = "aad:jobs"

    # CORS & Frontend
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"

    # Google Cloud / Gmail OAuth (FR-10)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/gmail/callback"
    max_email_attachment_bytes: int = 20 * 1024 * 1024  # 20 MB raw limit

    # Transactional SMTP (Password Reset)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    password_reset_ttl_seconds: int = 900  # 15 minutes

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() not in _NON_PROD_ENVS

    def assert_production_security(self) -> None:
        """Fail fast on insecure secret or cookie defaults outside dev/test environments."""
        if not self.is_production:
            return
        cleaned_secret = self.secret_key.strip()
        if (
            not cleaned_secret
            or cleaned_secret in _INSECURE_PLACEHOLDER_SECRETS
            or len(cleaned_secret) < 32
        ):
            raise ValueError(
                "Production configuration error: set a unique SECRET_KEY of at least 32 characters."
            )
        if not self.cookie_secure:
            raise ValueError(
                "Production configuration error: "
                "COOKIE_SECURE must be True outside development/test."
            )

    @model_validator(mode="after")
    def _validate_model_security(self) -> Self:
        self.assert_production_security()
        return self

    @property
    def gmail_oauth_configured(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from_email.strip())

    # Upload & Quota Limits
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_uncompressed_xlsx_bytes: int = 50 * 1024 * 1024  # 50 MB zip-bomb guard
    max_pdf_pages: int = 50
    max_spreadsheet_sheets: int = 50
    max_image_pixels: int = 40_000_000
    max_files_per_batch: int = 10
    max_files_per_project: int = 50
    upload_rate_limit_per_minute: int = 30

    # AI / Vision Provider
    ai_provider: str = "deterministic"
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-2.5-flash"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_storage_dir(self) -> Path:
        return Path(self.storage_dir).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
