
from functools import lru_cache
from pathlib import Path
from decimal import Decimal
import os

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    # Application
    app_name: str = "IPO Automation API"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str
    cors_origins: str = "http://localhost:5173"

    # Storage
    storage_root: Path = _BACKEND_DIR / "storage"
    max_upload_mb: int = Field(default=50, gt=0)
    allowed_extensions: list[str] = [
        ".pdf",
        ".xlsx",
        ".xls",
        ".csv",
        ".docx",
        ".pptx",
        ".html",
        ".htm",
    ]

    # OCR
    ocr_dpi: int = Field(default=300, gt=0)
    ocr_lang: str = "eng"
    tesseract_cmd: str | None = None

    # LLM
    llm_enabled: bool = False
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_timeout_s: int = Field(default=60, gt=0)
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6.1-terra"

    # Validation and snapshots
    snapshot_max_age_hours: int = Field(default=24, gt=0)
    display_tolerance: Decimal = Decimal("0.01")

    # Configuration directories
    catalogue_dir: Path = _BACKEND_DIR / "app" / "config_data"
    policy_dir: Path = _BACKEND_DIR / "app" / "config_data" / "policy"
    template_dir: Path = _BACKEND_DIR / "app" / "config_data" / "templates"

    # Logging
    log_level: str = "INFO"
    log_json: bool = True

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @model_validator(mode="after")
    def validate_settings(self):
        # Resolve relative storage_root against backend root if invoked outside backend/
        if (
            not self.storage_root.is_absolute()
            and not self.storage_root.exists()
            and (_BACKEND_DIR / self.storage_root).exists()
        ):
            self.storage_root = _BACKEND_DIR / self.storage_root

        # Validate storage directory
        if not self.storage_root.exists():
            raise ValueError(
                f"storage_root does not exist: {self.storage_root}"
            )

        if not self.storage_root.is_dir():
            raise ValueError(
                f"storage_root is not a directory: {self.storage_root}"
            )

        if not os.access(self.storage_root, os.W_OK):
            raise ValueError(
                f"storage_root is not writable: {self.storage_root}"
            )

        # Validate LLM configuration
        if self.llm_enabled:
            if not self.llm_api_key or not self.llm_api_key.get_secret_value():
                raise ValueError(
                    "llm_api_key is required when llm_enabled=True"
                )

            if not self.llm_model or not self.llm_model.strip():
                raise ValueError(
                    "llm_model is required when llm_enabled=True"
                )

        # Validate logging level
        valid_log_levels = {
            "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"
        }

        if self.log_level.upper() not in valid_log_levels:
            raise ValueError(
                f"Invalid log_level: {self.log_level}"
            )

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
