from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./data/learning_assistant.db"
    upload_dir: str = "./data/uploads"
    report_dir: str = "./data/reports"

    encryption_key: str = "dev-only-encryption-key-change-me"
    admin_username: str = "admin"
    admin_initial_password: str = "ChangeMe123!"

    session_ttl_hours: int = 24
    guest_tag_ttl_hours: int = 24
    cookie_secure: bool = False
    trust_proxy_headers: bool = False

    max_upload_size_mb: int = 50
    max_pdf_pages: int = 300
    allowed_extensions: str = ".pdf,.ppt,.pptx,.md"
    chunk_size_min: int = 500
    chunk_size_max: int = 1000
    retrieval_top_k: int = 5
    chat_history_turns: int = 10
    parse_timeout_seconds: int = 600
    exam_timeout_hours: int = 2

    model_timeout_seconds: int = 30
    model_failure_threshold: int = 3
    model_circuit_reset_minutes: int = 5
    builtin_fallback_enabled: bool = True
    allow_overseas_model: bool = False
    low_confidence_threshold: float = 0.6

    embedding_provider: str = "hashing"
    embedding_model: str = "hashing-v1"
    embedding_dim: int = 256
    prompt_version: str = "prompt-v1"
    rule_version: str = "rules-v1"
    privacy_notice_version: str = "2026-12-25-v1"

    access_log_retention_days: int = 90
    ai_log_retention_days: int = 180
    audit_log_retention_days: int = 180
    backup_purge_days: int = 7
    cleanup_interval_minutes: int = 60

    task_run_mode: str = "async"
    task_max_attempts: int = 2
    task_stuck_minutes: int = 10
    task_queue_alert_threshold: int = 20
    monthly_budget_alert_usd: float = 0.0
    pii_masking_enabled: bool = True
    clamav_enabled: bool = False
    clamav_path: str = "clamscan"
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if url.startswith("sqlite+aiosqlite://"):
            return url
        if url.startswith("sqlite:///"):
            return "sqlite+aiosqlite:///" + url[len("sqlite:///") :]
        return url

    @property
    def allowed_extension_set(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_extensions.split(",") if e.strip()}

    @property
    def data_dir(self) -> Path:
        return Path(self.upload_dir).resolve().parent

    def validate_production(self) -> None:
        if self.app_env == "production":
            if self.encryption_key == "dev-only-encryption-key-change-me":
                raise RuntimeError("ENCRYPTION_KEY must be set in production")
            if self.admin_initial_password == "ChangeMe123!":
                raise RuntimeError("ADMIN_INITIAL_PASSWORD must be set in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
