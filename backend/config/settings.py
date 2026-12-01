from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    groq_api_key: SecretStr | None = None
    tavily_api_key: SecretStr | None = None
    llm_model: str | None = None
    database_url: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0, le=1440)
    cors_origins: str = (
        "http://localhost:3000,http://localhost:5173,http://localhost:8501"
    )

    model_config = SettingsConfigDict(
        env_file=_PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @staticmethod
    def _is_missing(value: SecretStr | str | None) -> bool:
        if value is None:
            return True
        if isinstance(value, SecretStr):
            return not value.get_secret_value()
        return not value.strip()

    def missing_required_settings(self) -> list[str]:
        required = {
            "GROQ_API_KEY": self.groq_api_key,
            "TAVILY_API_KEY": self.tavily_api_key,
            "LLM_MODEL": self.llm_model,
            "DATABASE_URL": self.database_url,
            "JWT_SECRET_KEY": self.jwt_secret_key,
        }
        return [
            name
            for name, value in required.items()
            if self._is_missing(value)
        ]

    def require_complete_configuration(self) -> None:
        missing = self.missing_required_settings()
        if missing:
            raise ValueError(
                "Missing required configuration: " + ", ".join(missing)
            )
        self.require_jwt_configuration()

    def require_jwt_configuration(self) -> None:
        secret_key = self.jwt_secret_key
        if self._is_missing(secret_key):
            raise ValueError("Missing required configuration: JWT_SECRET_KEY")
        if self.jwt_algorithm not in {"HS256", "HS384", "HS512"}:
            raise ValueError("JWT_ALGORITHM must be HS256, HS384, or HS512.")
        if len(secret_key.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes.")

    @property
    def configured_cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    def require_llm_configuration(self) -> None:
        missing = [
            name
            for name, value in (
                ("GROQ_API_KEY", self.groq_api_key),
                ("LLM_MODEL", self.llm_model),
            )
            if self._is_missing(value)
        ]
        if missing:
            raise ValueError(
                "Missing required configuration: " + ", ".join(missing)
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
