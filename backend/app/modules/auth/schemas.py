from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.core.config import settings
from app.core.validators import normalize_and_validate_email
from app.modules.users.models import UserRole


class LoginRequest(BaseModel):
    """Credentials payload for internal employee authentication."""

    email: str
    password: SecretStr

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("password")
    @classmethod
    def _validate_password_non_empty(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value():
            raise ValueError("Password must not be empty.")
        return value


class TokenResponse(BaseModel):
    """Access and refresh token response returned after authentication."""

    access_token: str = Field(..., min_length=1, repr=False)
    refresh_token: str = Field(..., min_length=1, repr=False)
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(
        default_factory=lambda: settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        gt=0,
    )


class UserResponse(BaseModel):
    """Public-safe authenticated user profile serialized from User ORM model."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: UserRole


class LoginResponse(TokenResponse):
    """Authenticated login response containing tokens and public user profile."""

    user: UserResponse


class RefreshTokenRequest(BaseModel):
    """Payload containing an opaque refresh token for session rotation."""

    refresh_token: SecretStr

    @field_validator("refresh_token")
    @classmethod
    def _validate_refresh_token_non_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Refresh token must not be empty.")
        return value
