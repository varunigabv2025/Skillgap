from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "SkillGap Intelligence Engine"
    app_version: str = "0.9.0"
    environment: str = "development"
    debug: bool = False
    database_url: str = "postgresql+psycopg://skillgap:skillgap@localhost:5432/skillgap"
    model_artifact_path: Path = ROOT / "models"
    dataset_directory: Path = ROOT / "data" / "raw"
    configuration_directory: Path = ROOT / "data" / "config"
    allowed_cors_origins: list[str] = Field(default_factory=list)
    logging_level: str = "INFO"
    max_request_bytes: int = 1_048_576
    max_batch_size: int = 32
    max_explainability_profiles: int = 8
    model_version: str = "unknown"

    model_config = SettingsConfigDict(env_file=".env", env_prefix="SKILLGAP_", extra="ignore")

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        if value not in {"development", "test", "production"}:
            raise ValueError("environment must be development, test, or production")
        return value

    @field_validator("max_request_bytes", "max_batch_size", "max_explainability_profiles")
    @classmethod
    def positive_limits(cls, value: int) -> int:
        if value < 1:
            raise ValueError("configured request limits must be positive")
        return value

    @field_validator("allowed_cors_origins")
    @classmethod
    def validate_cors_origins(cls, values: list[str]) -> list[str]:
        from urllib.parse import urlsplit

        normalized = []
        for value in values:
            parsed = urlsplit(value)
            if (value == "*" or parsed.scheme not in {"http", "https"} or not parsed.netloc
                    or parsed.path or parsed.query or parsed.fragment):
                raise ValueError("CORS origins must be exact http(s) origins without paths or wildcards")
            normalized.append(value.rstrip("/"))
        return list(dict.fromkeys(normalized))


@lru_cache
def get_settings() -> Settings:
    return Settings()
