import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import AccessContext, Permission
from app.core.validators import escape_like_pattern
from app.db.errors import is_unique_constraint_violation
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactCreateRequest, ContactUpdateRequest
from app.modules.crm_access import (
    can_link_company_for_contact,
    contact_access_filter,
)
from app.modules.leads.models import Lead

ACTIVE_CONTACT_EMAIL_INDEX = "uq_contacts_active_email"
ACTIVE_PRIMARY_CONTACT_INDEX = "uq_contacts_active_primary_per_company"


class ContactNotFoundError(Exception):
    """Raised when a contact does not exist or is outside the caller's scope."""


class CompanyReferenceNotFoundError(Exception):
    """Raised when a referenced company does not exist or is outside the caller's scope."""


class ArchivedCompanyAssignmentError(Exception):
    """Raised when attempting to link a contact to an archived company."""


class DuplicateContactEmailError(Exception):
    """Raised when an active contact already uses the given email address."""


class DuplicatePrimaryContactError(Exception):
    """Raised when a company already has an active primary contact."""


class ContactArchivedError(Exception):
    """Raised when attempting a standard update on an archived contact."""


class PrimaryContactCompanyRequiredError(Exception):
    """Raised when a primary contact is missing a company association."""


class ContactCompanyLeadConflictError(Exception):
    """Raised when changing company_id conflicts with existing linked leads."""


def _commit_contact_with_integrity_handling(db: Session, contact: Contact) -> Contact:
    try:
        db.commit()
        db.refresh(contact)
    except IntegrityError as exc:
        db.rollback()
        if is_unique_constraint_violation(exc, ACTIVE_CONTACT_EMAIL_INDEX):
            raise DuplicateContactEmailError(
                "An active contact with this email already exists."
            ) from None
        if is_unique_constraint_violation(exc, ACTIVE_PRIMARY_CONTACT_INDEX):
            raise DuplicatePrimaryContactError(
                "An active primary contact already exists for this company."
            ) from None
        raise
    except Exception:
        db.rollback()
        raise
    return contact


def _lock_assignable_company(
    db: Session,
    company_id: uuid.UUID,
    access_context: AccessContext,
    permission: Permission,
) -> Company:
    company = db.execute(
        select(Company)
        .where(
            Company.id == company_id,
            can_link_company_for_contact(access_context, permission),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if company is None:
        raise CompanyReferenceNotFoundError("Company not found.")
    if company.is_archived:
        raise ArchivedCompanyAssignmentError(
            "Cannot assign an archived company to a contact."
        )
    return company


def _ensure_no_active_primary_conflict(
    db: Session,
    company_id: uuid.UUID,
    *,
    exclude_contact_id: uuid.UUID | None = None,
) -> None:
    filters = [
        Contact.company_id == company_id,
        Contact.is_primary.is_(True),
        Contact.is_archived.is_(False),
    ]
    if exclude_contact_id is not None:
        filters.append(Contact.id != exclude_contact_id)
    existing = db.execute(select(Contact.id).where(*filters)).scalar_one_or_none()
    if existing is not None:
        raise DuplicatePrimaryContactError(
            "An active primary contact already exists for this company."
        )


def _ensure_no_active_email_conflict(
    db: Session,
    email: str,
    *,
    exclude_contact_id: uuid.UUID | None = None,
) -> None:
    filters = [
        Contact.email == email,
        Contact.is_archived.is_(False),
    ]
    if exclude_contact_id is not None:
        filters.append(Contact.id != exclude_contact_id)
    existing = db.execute(select(Contact.id).where(*filters)).scalar_one_or_none()
    if existing is not None:
        raise DuplicateContactEmailError(
            "An active contact with this email already exists."
        )


def create_contact(
    db: Session,
    contact_data: ContactCreateRequest,
    access_context: AccessContext,
) -> Contact:
    """Create a CRM contact while enforcing company, email, and primary-contact rules."""
    if contact_data.company_id is not None:
        _lock_assignable_company(
            db,
            contact_data.company_id,
            access_context,
            Permission.CONTACTS_CREATE,
        )
        if contact_data.is_primary:
            _ensure_no_active_primary_conflict(db, contact_data.company_id)

    if contact_data.email is not None:
        _ensure_no_active_email_conflict(db, contact_data.email)

    contact = Contact(
        company_id=contact_data.company_id,
        full_name=contact_data.full_name,
        email=contact_data.email,
        phone=contact_data.phone,
        job_title=contact_data.job_title,
        linkedin_url=contact_data.linkedin_url,
        is_primary=contact_data.is_primary,
        notes=contact_data.notes,
        created_by_id=access_context.user.id,
        is_archived=False,
    )
    db.add(contact)
    return _commit_contact_with_integrity_handling(db, contact)


def list_contacts(
    db: Session,
    access_context: AccessContext,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    company_id: uuid.UUID | None = None,
    is_primary: bool | None = None,
    is_archived: bool | None = False,
) -> tuple[list[Contact], int]:
    """List contacts visible to the caller with pagination, search, and filters."""
    filters = [contact_access_filter(access_context, Permission.CONTACTS_READ)]

    if search is not None:
        cleaned_search = search.strip()
        if cleaned_search:
            pattern = f"%{escape_like_pattern(cleaned_search)}%"
            filters.append(
                or_(
                    Contact.full_name.ilike(pattern, escape="\\"),
                    Contact.email.ilike(pattern, escape="\\"),
                    Contact.phone.ilike(pattern, escape="\\"),
                    Contact.job_title.ilike(pattern, escape="\\"),
                )
            )
    if company_id is not None:
        filters.append(Contact.company_id == company_id)
    if is_primary is not None:
        filters.append(Contact.is_primary.is_(is_primary))
    if is_archived is not None:
        filters.append(Contact.is_archived.is_(is_archived))

    total = int(
        db.execute(select(func.count()).select_from(Contact).where(*filters)).scalar_one()
    )

    offset = (page - 1) * page_size
    items = list(
        db.execute(
            select(Contact)
            .where(*filters)
            .order_by(Contact.created_at.desc(), Contact.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return items, total


def get_contact_by_id(
    db: Session,
    contact_id: uuid.UUID,
    access_context: AccessContext,
) -> Contact:
    """Retrieve a contact visible to the caller or raise ContactNotFoundError."""
    contact = db.execute(
        select(Contact).where(
            Contact.id == contact_id,
            contact_access_filter(access_context, Permission.CONTACTS_READ),
        )
    ).scalar_one_or_none()
    if contact is None:
        raise ContactNotFoundError("Contact not found.")
    return contact


def update_contact(
    db: Session,
    contact_id: uuid.UUID,
    update_data: ContactUpdateRequest,
    access_context: AccessContext,
) -> Contact:
    """Update mutable contact fields safely inside a row-locked transaction."""
    contact = db.execute(
        select(Contact)
        .where(
            Contact.id == contact_id,
            contact_access_filter(access_context, Permission.CONTACTS_UPDATE),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if contact is None:
        raise ContactNotFoundError("Contact not found.")
    if contact.is_archived:
        raise ContactArchivedError("Archived contacts cannot be updated.")

    fields_set = update_data.model_fields_set
    effective_company_id = (
        update_data.company_id if "company_id" in fields_set else contact.company_id
    )
    effective_is_primary = (
        update_data.is_primary
        if "is_primary" in fields_set and update_data.is_primary is not None
        else contact.is_primary
    )
    if effective_is_primary and effective_company_id is None:
        raise PrimaryContactCompanyRequiredError(
            "A primary contact must be associated with a company."
        )

    company_changed = "company_id" in fields_set and update_data.company_id != contact.company_id
    if company_changed and update_data.company_id is not None:
        _lock_assignable_company(
            db,
            update_data.company_id,
            access_context,
            Permission.CONTACTS_UPDATE,
        )
        conflicting_lead = db.execute(
            select(Lead.id)
            .where(
                Lead.primary_contact_id == contact.id,
                Lead.company_id.is_not(None),
                Lead.company_id != update_data.company_id,
            )
            .limit(1)
        ).scalar_one_or_none()
        if conflicting_lead is not None:
            raise ContactCompanyLeadConflictError(
                "Contact cannot be reassigned to a company that conflicts with existing leads."
            )
    elif (
        effective_is_primary
        and effective_company_id is not None
        and "is_primary" in fields_set
    ):
        # Serialize primary-contact transitions for this company.
        _lock_assignable_company(
            db,
            effective_company_id,
            access_context,
            Permission.CONTACTS_UPDATE,
        )

    if effective_is_primary and effective_company_id is not None:
        _ensure_no_active_primary_conflict(
            db,
            effective_company_id,
            exclude_contact_id=contact.id,
        )

    if "email" in fields_set and update_data.email is not None and update_data.email != contact.email:
        _ensure_no_active_email_conflict(
            db,
            update_data.email,
            exclude_contact_id=contact.id,
        )

    for field_name in (
        "company_id",
        "full_name",
        "email",
        "phone",
        "job_title",
        "linkedin_url",
        "is_primary",
        "notes",
    ):
        if field_name in fields_set:
            setattr(contact, field_name, getattr(update_data, field_name))

    return _commit_contact_with_integrity_handling(db, contact)


def archive_contact(
    db: Session,
    contact_id: uuid.UUID,
    access_context: AccessContext,
) -> Contact:
    """Soft-archive a contact while preserving company and lead references."""
    contact = db.execute(
        select(Contact)
        .where(
            Contact.id == contact_id,
            contact_access_filter(access_context, Permission.CONTACTS_ARCHIVE),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if contact is None:
        raise ContactNotFoundError("Contact not found.")
    if contact.is_archived:
        return contact

    contact.is_archived = True
    return _commit_contact_with_integrity_handling(db, contact)
