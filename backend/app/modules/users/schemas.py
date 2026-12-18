from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    field_validator,
    model_validator,
)
from pydantic.types import SecretStr

from app.core.security import MAX_PASSWORD_LENGTH
from app.core.validators import normalize_and_validate_email
from app.modules.users.models import UserRole

MIN_PASSWORD_LENGTH = 8
MAX_FULL_NAME_LENGTH = 150

CreatableUserRole = Literal[UserRole.SALES_MANAGER, UserRole.SALES_EXECUTIVE]


def _validate_full_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Full name must not be blank.")
    if len(cleaned) > MAX_FULL_NAME_LENGTH:
        raise ValueError(
            f"Full name must not exceed {MAX_FULL_NAME_LENGTH} characters."
        )
    return cleaned


class UserCreateRequest(BaseModel):
    """Admin-only payload to create a Sales Manager or Sales Executive user."""

    model_config = ConfigDict(extra="forbid")

    full_name: str
    email: str
    password: SecretStr
    role: CreatableUserRole = UserRole.SALES_EXECUTIVE

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return _validate_full_name(value)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("password")
    @classmethod
    def _validate_password_policy(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw) < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
            )
        if len(raw) > MAX_PASSWORD_LENGTH:
            raise ValueError(
                f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
            )
        if not raw.strip():
            raise ValueError("Password must not be blank.")
        return value


class UserUpdateRequest(BaseModel):
    """Admin-only payload to update editable user profile attributes."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = None
    email: str | None = None
    role: UserRole | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_optional_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_full_name(value)

    @field_validator("email")
    @classmethod
    def _clean_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_and_validate_email(value)

    @model_validator(mode="after")
    def _require_non_empty_update(self) -> "UserUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"Field '{field_name}' cannot be null.")
        return self


class UserStatusUpdateRequest(BaseModel):
    """Admin-only payload to activate or deactivate a user account."""

    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class UserManagementResponse(BaseModel):
    """Admin-facing user details excluding password_hash and session secrets."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserListResponse(BaseModel):
    """Paginated listing of internal users."""

    items: list[UserManagementResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
