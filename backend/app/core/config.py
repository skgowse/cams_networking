from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SmartAttend AI"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Security
    JWT_SECRET_KEY: str = "CHANGE_ME_DEV_ONLY_MIN_32_CHARS_REPLACE_IN_PROD"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ENCRYPTION_MASTER_KEY: str = ""
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SEC: int = 60
    TRUSTED_HOSTS: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )

    # Database & Redis
    DATABASE_URL: str = "sqlite+pysqlite:///./smartattend_dev.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # Networking (Decoupled from AI Engine)
    NETWORK_MONITOR_MODE: Literal["simulated", "icmp_tcp", "snmp"] = "simulated"
    NETWORK_PROBE_INTERVAL_SEC: int = 30

    # Vendor-Agnostic CCTV & Streaming (Backend-only)
    CCTV_ADAPTER_MODE: Literal["simulated", "rtsp", "onvif", "hybrid"] = "simulated"
    STREAM_PROXY_ENABLED: bool = True

    # AI Processing (Independent of Networking; NEVER posts directly to eCAP)
    AI_ENABLED: bool = True
    AI_FACE_DETECTOR_MODE: Literal["auto", "insightface", "fallback"] = "auto"
    AI_MIN_CONFIDENCE_PRESENT: float = 0.78
    AI_MIN_CONFIDENCE_REVIEW: float = 0.55
    AI_MIN_FRAMES_FOR_PRESENT: int = 3
    AI_ALLOW_AUTO_SUBMIT_TO_ECAP: bool = False

    # eCAP
    ECAP_ADAPTER_MODE: Literal["simulated", "rest", "sdk"] = "simulated"
    ECAP_BASE_URL: str = "https://ecap-placeholder.college.edu.invalid"
    ECAP_TIMEOUT_SEC: int = 15

    # Bulk Data Import / Export
    IMPORT_MAX_FILE_BYTES: int = 10 * 1024 * 1024
    IMPORT_MAX_ROWS: int = 10000
    IMPORT_MAX_COLS: int = 50
    IMPORT_BACKGROUND_THRESHOLD: int = 250
    VIDEO_TEST_MAX_BYTES: int = 250 * 1024 * 1024


def validate_production_settings(settings: Settings) -> list[str]:
    """Return security configuration violations for staging/production deployments."""
    errors: list[str] = []
    if settings.AI_ALLOW_AUTO_SUBMIT_TO_ECAP:
        errors.append("AI_ALLOW_AUTO_SUBMIT_TO_ECAP must remain false")

    if settings.APP_ENV in ("staging", "production"):
        if settings.DEBUG:
            errors.append("DEBUG must be false in staging/production")
        if (
            not settings.JWT_SECRET_KEY
            or settings.JWT_SECRET_KEY.startswith("CHANGE_ME")
            or len(settings.JWT_SECRET_KEY) < 32
        ):
            errors.append("JWT_SECRET_KEY must be replaced with a >=32-char secret")
        if not settings.ENCRYPTION_MASTER_KEY or settings.ENCRYPTION_MASTER_KEY.startswith(
            "CHANGE_ME"
        ):
            errors.append("ENCRYPTION_MASTER_KEY must be set to a valid Fernet key")
        else:
            from cryptography.fernet import Fernet

            try:
                Fernet(settings.ENCRYPTION_MASTER_KEY.encode("utf-8"))
            except Exception:
                errors.append("ENCRYPTION_MASTER_KEY must be a valid 32-byte urlsafe base64 key")
        if "*" in settings.CORS_ORIGINS:
            errors.append("Wildcard CORS origin '*' is forbidden in staging/production")
    return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()
