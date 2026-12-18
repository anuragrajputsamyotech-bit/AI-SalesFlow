import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.companies.models import Company
    from app.modules.contacts.models import Contact
    from app.modules.users.models import User


def _str_enum_type(enum_cls: type[StrEnum], *, name: str, length: int) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Lead(Base):
    """Sales opportunity tracked through the AI SalesFlow pipeline.

    Cross-table invariant (must be enforced in the transactional service layer
    with row locking, because PostgreSQL CHECK constraints cannot validate across
    tables): whenever both ``company_id`` and ``primary_contact_id`` are set and
    the referenced contact has a non-null ``company_id``, ``Lead.company_id``
    must equal ``Contact.company_id``.
    """

    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint("length(btrim(title)) > 0", name="title_not_blank"),
        CheckConstraint(
            "estimated_budget IS NULL OR estimated_budget >= 0",
            name="estimated_budget_non_negative",
        ),
        CheckConstraint(
            "currency = upper(btrim(currency)) AND char_length(currency) = 3",
            name="currency_iso_code",
        ),
        Index("ix_leads_status_is_archived", "status", "is_archived"),
        Index("ix_leads_assigned_to_id_status", "assigned_to_id", "status"),
        Index("ix_leads_company_id", "company_id"),
        Index("ix_leads_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=True,
    )
    primary_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("contacts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[LeadStatus] = mapped_column(
        _str_enum_type(LeadStatus, name="lead_status", length=40),
        nullable=False,
        default=LeadStatus.NEW,
        server_default=text("'new'"),
    )
    priority: Mapped[LeadPriority] = mapped_column(
        _str_enum_type(LeadPriority, name="lead_priority", length=20),
        nullable=False,
        default=LeadPriority.MEDIUM,
        server_default=text("'medium'"),
    )
    source: Mapped[LeadSource] = mapped_column(
        _str_enum_type(LeadSource, name="lead_source", length=30),
        nullable=False,
        default=LeadSource.OTHER,
        server_default=text("'other'"),
    )
    estimated_budget: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
        server_default=text("'USD'"),
    )
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    next_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    close_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    company: Mapped["Company | None"] = relationship(
        "Company",
        back_populates="leads",
        foreign_keys=[company_id],
        lazy="raise",
    )
    primary_contact: Mapped["Contact | None"] = relationship(
        "Contact",
        back_populates="leads",
        foreign_keys=[primary_contact_id],
        lazy="raise",
    )
    assigned_to: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[assigned_to_id],
        lazy="raise",
    )
    created_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_id],
        lazy="raise",
    )
    activities: Mapped[list["LeadActivity"]] = relationship(
        "LeadActivity",
        back_populates="lead",
        foreign_keys="LeadActivity.lead_id",
        order_by="LeadActivity.occurred_at, LeadActivity.created_at",
        passive_deletes=True,
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<Lead(id={self.id!r}, title={self.title!r}, "
            f"status={self.status!r}, is_archived={self.is_archived!r})>"
        )


class LeadActivity(Base):
    """Append-only audit and communication history event for a sales lead."""

    __tablename__ = "lead_activities"
    __table_args__ = (
        CheckConstraint("length(btrim(summary)) > 0", name="summary_not_blank"),
        Index("ix_lead_activities_lead_id_occurred_at", "lead_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    activity_type: Mapped[LeadActivityType] = mapped_column(
        _str_enum_type(LeadActivityType, name="lead_activity_type", length=40),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    lead: Mapped["Lead"] = relationship(
        "Lead",
        back_populates="activities",
        foreign_keys=[lead_id],
        lazy="raise",
    )
    actor: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[actor_id],
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<LeadActivity(id={self.id!r}, lead_id={self.lead_id!r}, "
            f"activity_type={self.activity_type!r}, occurred_at={self.occurred_at!r})>"
        )
