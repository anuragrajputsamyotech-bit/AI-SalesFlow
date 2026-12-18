import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import CompanySize
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.contacts.models import Contact
    from app.modules.leads.models import Lead
    from app.modules.users.models import User


class Company(Base):
    """Client organization record in the AI SalesFlow CRM."""

    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="name_not_blank"),
        CheckConstraint(
            "normalized_name = lower(btrim(normalized_name)) AND length(btrim(normalized_name)) > 0",
            name="normalized_name_valid",
        ),
        CheckConstraint(
            "domain IS NULL OR (domain = lower(btrim(domain)) AND length(btrim(domain)) > 0)",
            name="domain_lowercase",
        ),
        Index(
            "uq_companies_active_domain",
            "domain",
            unique=True,
            postgresql_where=text("domain IS NOT NULL AND is_archived = false"),
        ),
        Index("ix_companies_normalized_name", "normalized_name"),
        Index("ix_companies_is_archived_created_at", "is_archived", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    company_size: Mapped[CompanySize | None] = mapped_column(
        SAEnum(
            CompanySize,
            name="company_size",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=True,
    )
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    created_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_id],
        lazy="raise",
    )
    contacts: Mapped[list["Contact"]] = relationship(
        "Contact",
        back_populates="company",
        foreign_keys="Contact.company_id",
        passive_deletes=True,
        lazy="raise",
    )
    leads: Mapped[list["Lead"]] = relationship(
        "Lead",
        back_populates="company",
        foreign_keys="Lead.company_id",
        passive_deletes=True,
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<Company(id={self.id!r}, name={self.name!r}, "
            f"is_archived={self.is_archived!r})>"
        )
