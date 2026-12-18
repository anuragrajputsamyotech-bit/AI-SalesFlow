from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.core.enums import CompanySize
from app.core.validators import (
    normalize_and_validate_domain,
    normalize_and_validate_url,
    normalize_optional_text,
    normalize_required_text,
)

MAX_COMPANY_NAME_LENGTH = 200
MAX_COMPANY_URL_LENGTH = 255
MAX_LINKEDIN_URL_LENGTH = 500
MAX_SHORT_TEXT_LENGTH = 100


def _validate_company_fields(cls, field_name: str, value: str | None) -> str | None:
    if value is None:
        return None
    if field_name == "name":
        return normalize_required_text(
            value,
            field_name="Company name",
            max_length=MAX_COMPANY_NAME_LENGTH,
        )
    if field_name == "domain":
        return normalize_and_validate_domain(value)
    if field_name == "website":
        return normalize_and_validate_url(
            value,
            field_name="Website",
            max_length=MAX_COMPANY_URL_LENGTH,
        )
    if field_name == "linkedin_url":
        return normalize_and_validate_url(
            value,
            field_name="LinkedIn URL",
            max_length=MAX_LINKEDIN_URL_LENGTH,
            require_linkedin=True,
        )
    if field_name in {"industry", "country", "city"}:
        return normalize_optional_text(
            value,
            field_name=field_name.capitalize(),
            max_length=MAX_SHORT_TEXT_LENGTH,
        )
    return normalize_optional_text(value, field_name="Description")


class _BaseCompanyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("domain", check_fields=False)
    @classmethod
    def _clean_domain(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "domain", value)

    @field_validator("website", check_fields=False)
    @classmethod
    def _clean_website(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "website", value)

    @field_validator("linkedin_url", check_fields=False)
    @classmethod
    def _clean_linkedin(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "linkedin_url", value)

    @field_validator("industry", check_fields=False)
    @classmethod
    def _clean_industry(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "industry", value)

    @field_validator("country", check_fields=False)
    @classmethod
    def _clean_country(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "country", value)

    @field_validator("city", check_fields=False)
    @classmethod
    def _clean_city(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "city", value)

    @field_validator("description", check_fields=False)
    @classmethod
    def _clean_description(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "description", value)


class CompanyCreateRequest(_BaseCompanyPayload):
    """Payload to create a CRM company."""

    name: str
    website: str | None = None
    domain: str | None = None
    industry: str | None = None
    company_size: CompanySize | None = None
    country: str | None = None
    city: str | None = None
    linkedin_url: str | None = None
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = _validate_company_fields(cls, "name", value)
        assert cleaned is not None
        return cleaned


class CompanyUpdateRequest(_BaseCompanyPayload):
    """Partial update payload for editable CRM company fields."""

    name: str | None = None
    website: str | None = None
    domain: str | None = None
    industry: str | None = None
    company_size: CompanySize | None = None
    country: str | None = None
    city: str | None = None
    linkedin_url: str | None = None
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        return _validate_company_fields(cls, "name", value)

    @model_validator(mode="after")
    def _validate_non_empty_and_required_fields(self) -> "CompanyUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Field 'name' cannot be null.")
        return self


class CompanyResponse(BaseModel):
    """Public CRM company representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    normalized_name: str
    website: str | None
    domain: str | None
    industry: str | None
    company_size: CompanySize | None
    country: str | None
    city: str | None
    linkedin_url: str | None
    description: str | None
    created_by_id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class CompanyListResponse(BaseModel):
    """Paginated listing of CRM companies."""

    items: list[CompanyResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
