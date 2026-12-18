import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.companies.models import Company
    from app.modules.leads.models import Lead
    from app.modules.users.models import User


class Contact(Base):
    """Point of contact optionally associated with a CRM company.

    Cross-table invariant (enforced in the transactional service layer with row
    locking, not via PostgreSQL CHECK constraints): changing ``company_id`` on a
    contact must remain consistent with any ``Lead`` rows referencing this contact
    via ``primary_contact_id``.
    """

    __tablename__ = "contacts"
    __table_args__ = (
        CheckConstraint("length(btrim(full_name)) > 0", name="full_name_not_blank"),
        CheckConstraint(
            "email IS NULL OR (email = lower(btrim(email)) AND length(btrim(email)) > 0)",
            name="email_lowercase",
        ),
        Index("ix_contacts_company_id", "company_id"),
        Index(
            "uq_contacts_active_email",
            "email",
            unique=True,
            postgresql_where=text("email IS NOT NULL AND is_archived = false"),
        ),
        Index(
            "uq_contacts_active_primary_per_company",
            "company_id",
            unique=True,
            postgresql_where=text(
                "company_id IS NOT NULL AND is_primary = true AND is_archived = false"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=True,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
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
        back_populates="contacts",
        foreign_keys=[company_id],
        lazy="raise",
    )
    created_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_id],
        lazy="raise",
    )
    leads: Mapped[list["Lead"]] = relationship(
        "Lead",
        back_populates="primary_contact",
        foreign_keys="Lead.primary_contact_id",
        passive_deletes=True,
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<Contact(id={self.id!r}, full_name={self.full_name!r}, "
            f"company_id={self.company_id!r}, is_archived={self.is_archived!r})>"
        )
