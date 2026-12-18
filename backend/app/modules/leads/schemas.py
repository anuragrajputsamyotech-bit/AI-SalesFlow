from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import (
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.core.validators import (
    ensure_utc_datetime,
    normalize_currency_code,
    normalize_optional_text,
    normalize_required_text,
)
from app.modules.leads.transitions import (
    CLOSE_REASON_REQUIRED_STATUSES,
    CLOSED_STATUSES,
)

MAX_LEAD_TITLE_LENGTH = 200
MAX_CLOSE_REASON_LENGTH = 300
MAX_ACTIVITY_SUMMARY_LENGTH = 255

MANUAL_LEAD_ACTIVITY_TYPES: frozenset[LeadActivityType] = frozenset(
    {
        LeadActivityType.NOTE,
        LeadActivityType.CALL,
        LeadActivityType.EMAIL_LOGGED,
        LeadActivityType.WHATSAPP_LOGGED,
        LeadActivityType.MEETING,
        LeadActivityType.FOLLOW_UP,
    }
)


def _validate_finite_budget(value: Decimal | None) -> Decimal | None:
    if value is not None and not value.is_finite():
        raise ValueError("Estimated budget must be a finite decimal value.")
    return value


class _BaseLeadPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("description", check_fields=False)
    @classmethod
    def _clean_description(cls, value: str | None) -> str | None:
        return normalize_optional_text(value, field_name="Description")

    @field_validator("estimated_budget", check_fields=False)
    @classmethod
    def _clean_budget(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_budget(value)

    @field_validator("next_follow_up_at", check_fields=False)
    @classmethod
    def _clean_follow_up(cls, value: datetime | None) -> datetime | None:
        return ensure_utc_datetime(value, field_name="Next follow-up timestamp")


class LeadCreateRequest(_BaseLeadPayload):
    """Payload to create a CRM sales lead."""

    title: str
    description: str | None = None
    company_id: UUID | None = None
    primary_contact_id: UUID | None = None
    status: LeadStatus = LeadStatus.NEW
    priority: LeadPriority = LeadPriority.MEDIUM
    source: LeadSource = LeadSource.OTHER
    estimated_budget: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    currency: str = "USD"
    assigned_to_id: UUID | None = None
    next_follow_up_at: datetime | None = None
    close_reason: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return normalize_required_text(
            value,
            field_name="Title",
            max_length=MAX_LEAD_TITLE_LENGTH,
        )

    @field_validator("currency")
    @classmethod
    def _clean_currency(cls, value: str) -> str:
        return normalize_currency_code(value)

    @field_validator("close_reason")
    @classmethod
    def _clean_close_reason(cls, value: str | None) -> str | None:
        return normalize_optional_text(
            value,
            field_name="Close reason",
            max_length=MAX_CLOSE_REASON_LENGTH,
        )

    @model_validator(mode="after")
    def _validate_close_reason_rules(self) -> "LeadCreateRequest":
        if self.status in CLOSE_REASON_REQUIRED_STATUSES and self.close_reason is None:
            raise ValueError(
                "Close reason is required when creating a lost or disqualified lead."
            )
        if self.status not in CLOSED_STATUSES and self.close_reason is not None:
            raise ValueError("Close reason is only allowed for closed lead statuses.")
        return self


class LeadUpdateRequest(_BaseLeadPayload):
    """Partial update payload for editable lead metadata (excludes status/assignment)."""

    title: str | None = None
    description: str | None = None
    company_id: UUID | None = None
    primary_contact_id: UUID | None = None
    priority: LeadPriority | None = None
    source: LeadSource | None = None
    estimated_budget: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    currency: str | None = None
    next_follow_up_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def _clean_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_required_text(
            value,
            field_name="Title",
            max_length=MAX_LEAD_TITLE_LENGTH,
        )

    @field_validator("currency")
    @classmethod
    def _clean_optional_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_currency_code(value)

    @model_validator(mode="after")
    def _validate_non_empty_and_required_fields(self) -> "LeadUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")
        for required_field in ("title", "priority", "source", "currency"):
            if (
                required_field in self.model_fields_set
                and getattr(self, required_field) is None
            ):
                raise ValueError(f"Field '{required_field}' cannot be null.")
        return self


class LeadAssignRequest(BaseModel):
    """Payload to assign or unassign a lead owner."""

    model_config = ConfigDict(extra="forbid")

    assigned_to_id: UUID | None


class LeadStatusUpdateRequest(BaseModel):
    """Payload to transition a lead to a new pipeline status."""

    model_config = ConfigDict(extra="forbid")

    status: LeadStatus
    close_reason: str | None = None

    @field_validator("close_reason")
    @classmethod
    def _clean_close_reason(cls, value: str | None) -> str | None:
        return normalize_optional_text(
            value,
            field_name="Close reason",
            max_length=MAX_CLOSE_REASON_LENGTH,
        )

    @model_validator(mode="after")
    def _validate_close_reason_rules(self) -> "LeadStatusUpdateRequest":
        if self.status in CLOSE_REASON_REQUIRED_STATUSES and self.close_reason is None:
            raise ValueError(
                "Close reason is required when transitioning to lost or disqualified."
            )
        if self.status not in CLOSED_STATUSES and self.close_reason is not None:
            raise ValueError(
                "Close reason is only allowed when transitioning to a closed status."
            )
        return self


class LeadResponse(BaseModel):
    """Public CRM sales lead representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None
    company_id: UUID | None
    primary_contact_id: UUID | None
    status: LeadStatus
    priority: LeadPriority
    source: LeadSource
    estimated_budget: Decimal | None
    currency: str
    assigned_to_id: UUID | None
    created_by_id: UUID
    last_activity_at: datetime | None
    next_follow_up_at: datetime | None
    close_reason: str | None
    closed_at: datetime | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class LeadListResponse(BaseModel):
    """Paginated listing of CRM leads."""

    items: list[LeadResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class LeadActivityCreateRequest(BaseModel):
    """Append-only payload for manually logging an activity on a lead."""

    model_config = ConfigDict(extra="forbid")

    activity_type: LeadActivityType
    summary: str
    details: str | None = None
    metadata_json: dict[str, Any] | None = None
    occurred_at: datetime | None = None

    @field_validator("activity_type")
    @classmethod
    def _restrict_manual_activity_types(
        cls,
        value: LeadActivityType,
    ) -> LeadActivityType:
        if value not in MANUAL_LEAD_ACTIVITY_TYPES:
            raise ValueError(
                "System-generated activity types cannot be submitted directly."
            )
        return value

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, value: str) -> str:
        return normalize_required_text(
            value,
            field_name="Activity summary",
            max_length=MAX_ACTIVITY_SUMMARY_LENGTH,
        )

    @field_validator("details")
    @classmethod
    def _clean_details(cls, value: str | None) -> str | None:
        return normalize_optional_text(value, field_name="Details")

    @field_validator("occurred_at")
    @classmethod
    def _clean_occurred_at(cls, value: datetime | None) -> datetime | None:
        return ensure_utc_datetime(value, field_name="Occurred timestamp")


class LeadActivityResponse(BaseModel):
    """Public CRM lead activity audit representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lead_id: UUID
    actor_id: UUID | None
    activity_type: LeadActivityType
    summary: str
    details: str | None
    metadata_json: dict[str, Any] | None
    occurred_at: datetime
    created_at: datetime


class LeadActivityListResponse(BaseModel):
    """Paginated chronological timeline of lead activities."""

    items: list[LeadActivityResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
