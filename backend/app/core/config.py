from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"

MIN_SECRET_KEY_BYTES = 32
ALLOWED_JWT_ALGORITHM = "HS256"
KNOWN_PLACEHOLDER_SECRETS = frozenset(
    {
        "change-me",
        "changeme",
        "change-me-to-a-long-random-secret-key",
        "secret",
        "secret-key",
        "your-secret-key",
        "your-jwt-secret",
        "replace-me",
        "placeholder",
    }
)


def validate_secret_key_value(secret_key: str | None) -> str:
    """Validate that SECRET_KEY is explicitly configured, non-placeholder, and >= 32 bytes."""
    if secret_key is None or not secret_key.strip():
        raise ValueError("SECRET_KEY must be explicitly configured.")

    normalized = secret_key.strip().lower()
    if normalized in KNOWN_PLACEHOLDER_SECRETS or normalized.startswith(
        ("change-me", "changeme", "your-", "replace-me", "placeholder")
    ):
        raise ValueError("SECRET_KEY must not use a placeholder value.")

    if len(secret_key.encode("utf-8")) < MIN_SECRET_KEY_BYTES:
        raise ValueError(
            f"SECRET_KEY must be at least {MIN_SECRET_KEY_BYTES} UTF-8 bytes long."
        )

    return secret_key


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and process environment."""

    APP_NAME: str = "AI SalesFlow"
    DEBUG: bool = False

    DATABASE_URL: str

    SECRET_KEY: str | None = None
    ALGORITHM: str = ALLOWED_JWT_ALGORITHM
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    GEMINI_API_KEY: str | None = None
    REDIS_URL: str | None = None

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def _validate_secret_key_when_set(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_secret_key_value(value)

    @field_validator("ALGORITHM")
    @classmethod
    def _validate_algorithm(cls, value: str) -> str:
        if value != ALLOWED_JWT_ALGORITHM:
            raise ValueError(f"ALGORITHM must be '{ALLOWED_JWT_ALGORITHM}'.")
        return value

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES", "REFRESH_TOKEN_EXPIRE_DAYS")
    @classmethod
    def _validate_positive_lifetime(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Token expiration lifetime must be greater than zero.")
        return value

    @model_validator(mode="after")
    def _enforce_secret_key_in_production(self) -> "Settings":
        if not self.DEBUG:
            validate_secret_key_value(self.SECRET_KEY)
        return self

    def get_jwt_secret_key(self) -> str:
        """Return a validated SECRET_KEY for JWT signing and verification."""
        return validate_secret_key_value(self.SECRET_KEY)


settings = Settings()
