from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool, field_validator, model_validator

from app.core.validators import (
    normalize_and_validate_email,
    normalize_and_validate_phone,
    normalize_and_validate_url,
    normalize_optional_text,
    normalize_required_text,
)

MAX_CONTACT_NAME_LENGTH = 150
MAX_JOB_TITLE_LENGTH = 120
MAX_LINKEDIN_URL_LENGTH = 500


def _clean_optional_email(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.strip():
        return None
    return normalize_and_validate_email(value)


class _BaseContactPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("email", check_fields=False)
    @classmethod
    def _clean_email(cls, value: str | None) -> str | None:
        return _clean_optional_email(value)

    @field_validator("phone", check_fields=False)
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalize_and_validate_phone(value)

    @field_validator("job_title", check_fields=False)
    @classmethod
    def _clean_job_title(cls, value: str | None) -> str | None:
        return normalize_optional_text(
            value,
            field_name="Job title",
            max_length=MAX_JOB_TITLE_LENGTH,
        )

    @field_validator("linkedin_url", check_fields=False)
    @classmethod
    def _clean_linkedin(cls, value: str | None) -> str | None:
        return normalize_and_validate_url(
            value,
            field_name="LinkedIn URL",
            max_length=MAX_LINKEDIN_URL_LENGTH,
            require_linkedin=True,
        )

    @field_validator("notes", check_fields=False)
    @classmethod
    def _clean_notes(cls, value: str | None) -> str | None:
        return normalize_optional_text(value, field_name="Notes")


class ContactCreateRequest(_BaseContactPayload):
    """Payload to create a CRM contact."""

    company_id: UUID | None = None
    full_name: str
    email: str | None = None
    phone: str | None = None
    job_title: str | None = None
    linkedin_url: str | None = None
    is_primary: StrictBool = False
    notes: str | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return normalize_required_text(
            value,
            field_name="Full name",
            max_length=MAX_CONTACT_NAME_LENGTH,
        )

    @model_validator(mode="after")
    def _validate_primary_requires_company(self) -> "ContactCreateRequest":
        if self.is_primary and self.company_id is None:
            raise ValueError("A primary contact must be associated with a company.")
        return self


class ContactUpdateRequest(_BaseContactPayload):
    """Partial update payload for editable CRM contact fields."""

    company_id: UUID | None = None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    job_title: str | None = None
    linkedin_url: str | None = None
    is_primary: StrictBool | None = None
    notes: str | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_optional_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_required_text(
            value,
            field_name="Full name",
            max_length=MAX_CONTACT_NAME_LENGTH,
        )

    @model_validator(mode="after")
    def _validate_non_empty_and_required_fields(self) -> "ContactUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")
        for required_field in ("full_name", "is_primary"):
            if required_field in self.model_fields_set and getattr(self, required_field) is None:
                raise ValueError(f"Field '{required_field}' cannot be null.")
        if (
            "is_primary" in self.model_fields_set
            and self.is_primary is True
            and "company_id" in self.model_fields_set
            and self.company_id is None
        ):
            raise ValueError("A primary contact must be associated with a company.")
        return self


class ContactResponse(BaseModel):
    """Public CRM contact representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID | None
    full_name: str
    email: str | None
    phone: str | None
    job_title: str | None
    linkedin_url: str | None
    is_primary: bool
    notes: str | None
    created_by_id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class ContactListResponse(BaseModel):
    """Paginated listing of CRM contacts."""

    items: list[ContactResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
