import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.enums import (
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.core.permissions import AccessContext, Permission, resolve_access_context
from app.core.validators import escape_like_pattern
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.crm_access import (
    can_link_company_for_permission,
    can_link_contact_for_permission,
    lead_access_filter,
)
from app.modules.leads.models import Lead, LeadActivity
from app.modules.leads.schemas import (
    LeadActivityCreateRequest,
    LeadAssignRequest,
    LeadCreateRequest,
    LeadStatusUpdateRequest,
    LeadUpdateRequest,
)
from app.modules.leads.transitions import CLOSED_STATUSES, is_transition_allowed
from app.modules.users.models import User


class LeadNotFoundError(Exception):
    """Raised when a lead does not exist or is outside the caller's scope."""


class LeadCompanyNotFoundError(Exception):
    """Raised when a referenced company does not exist or is inaccessible."""


class LeadContactNotFoundError(Exception):
    """Raised when a referenced contact does not exist or is inaccessible."""


class LeadAssigneeNotFoundError(Exception):
    """Raised when a target assignee user does not exist."""


class InsufficientLeadPermissionError(Exception):
    """Raised when a caller attempts an action requiring a separate lead permission."""


class LeadArchivedError(Exception):
    """Raised when attempting to mutate an archived lead."""


class ArchivedCompanyReferenceError(Exception):
    """Raised when attempting to link an archived company to a lead."""


class ArchivedContactReferenceError(Exception):
    """Raised when attempting to link an archived contact to a lead."""


class LeadCompanyContactMismatchError(Exception):
    """Raised when a lead's company_id conflicts with its primary_contact's company."""


class InvalidLeadStatusTransitionError(Exception):
    """Raised when a requested lead status transition is disallowed."""


class IneligibleLeadAssigneeError(Exception):
    """Raised when a target user is inactive or lacks lead-handling permissions."""


def _commit_and_refresh(db: Session, entity: object) -> None:
    try:
        db.commit()
        db.refresh(entity)
    except Exception:
        db.rollback()
        raise


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _record_lead_activity(
    db: Session,
    lead: Lead,
    *,
    actor_id: uuid.UUID,
    activity_type: LeadActivityType,
    summary: str,
    details: str | None = None,
    metadata_json: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> LeadActivity:
    effective_occurred_at = _normalize_utc(occurred_at or datetime.now(timezone.utc))
    activity = LeadActivity(
        lead_id=lead.id,
        actor_id=actor_id,
        activity_type=activity_type,
        summary=summary[:255],
        details=details,
        metadata_json=metadata_json,
        occurred_at=effective_occurred_at,
    )
    db.add(activity)

    if lead.last_activity_at is None:
        lead.last_activity_at = effective_occurred_at
    else:
        current_last = _normalize_utc(lead.last_activity_at)
        if effective_occurred_at > current_last:
            lead.last_activity_at = effective_occurred_at

    return activity


def _resolve_and_lock_company_and_contact(
    db: Session,
    *,
    access_context: AccessContext,
    permission: Permission,
    company_id: uuid.UUID | None,
    primary_contact_id: uuid.UUID | None,
    company_changed: bool,
    contact_changed: bool,
) -> None:
    """Lock Contact then Company (consistent global lock order) and verify consistency."""
    if not company_changed and not contact_changed:
        return

    contact: Contact | None = None
    if primary_contact_id is not None:
        contact_filters = [Contact.id == primary_contact_id]
        if contact_changed:
            contact_filters.append(
                can_link_contact_for_permission(access_context, permission)
            )
        contact = db.execute(
            select(Contact)
            .where(*contact_filters)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if contact is None:
            raise LeadContactNotFoundError("Contact not found.")
        if contact_changed and contact.is_archived:
            raise ArchivedContactReferenceError(
                "Cannot assign an archived contact to a lead."
            )

    if company_id is not None:
        company_filters = [Company.id == company_id]
        if company_changed:
            company_filters.append(
                can_link_company_for_permission(access_context, permission)
            )
        company = db.execute(
            select(Company)
            .where(*company_filters)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if company is None:
            raise LeadCompanyNotFoundError("Company not found.")
        if company_changed and company.is_archived:
            raise ArchivedCompanyReferenceError(
                "Cannot assign an archived company to a lead."
            )

    if contact is not None and contact.company_id is not None:
        if company_id != contact.company_id:
            raise LeadCompanyContactMismatchError(
                "Lead company_id must match the primary contact's company."
            )


def _lock_and_validate_assignee(db: Session, target_user_id: uuid.UUID) -> User:
    target_user = db.execute(
        select(User)
        .where(User.id == target_user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if target_user is None:
        raise LeadAssigneeNotFoundError("Target assignee user not found.")
    if not target_user.is_active:
        raise IneligibleLeadAssigneeError(
            "Cannot assign a lead to an inactive user."
        )

    assignee_context = resolve_access_context(target_user, db=db)
    if not (
        assignee_context.has_permission(Permission.LEADS_READ)
        and assignee_context.has_permission(Permission.LEADS_UPDATE)
    ):
        raise IneligibleLeadAssigneeError(
            "Target user is not authorized to handle assigned leads."
        )
    return target_user


def _lock_accessible_lead(
    db: Session,
    lead_id: uuid.UUID,
    access_context: AccessContext,
    permission: Permission,
) -> Lead:
    lead = db.execute(
        select(Lead)
        .where(
            Lead.id == lead_id,
            lead_access_filter(access_context, permission),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if lead is None:
        raise LeadNotFoundError("Lead not found.")
    return lead


def create_lead(
    db: Session,
    lead_data: LeadCreateRequest,
    access_context: AccessContext,
) -> Lead:
    """Create a Lead and its initial LeadActivity inside a single transaction."""
    if (
        lead_data.assigned_to_id is not None
        and lead_data.assigned_to_id != access_context.user.id
        and not access_context.has_permission(Permission.LEADS_ASSIGN)
    ):
        raise InsufficientLeadPermissionError(
            "Insufficient permissions to assign leads to another user."
        )

    if lead_data.status != LeadStatus.NEW:
        if not access_context.has_permission(Permission.LEADS_TRANSITION_STATUS):
            raise InsufficientLeadPermissionError(
                "Insufficient permissions to set a non-default initial lead status."
            )
        if not is_transition_allowed(LeadStatus.NEW, lead_data.status):
            raise InvalidLeadStatusTransitionError(
                f"Cannot create lead directly in status '{lead_data.status}'."
            )

    _resolve_and_lock_company_and_contact(
        db,
        access_context=access_context,
        permission=Permission.LEADS_CREATE,
        company_id=lead_data.company_id,
        primary_contact_id=lead_data.primary_contact_id,
        company_changed=True,
        contact_changed=True,
    )

    if lead_data.assigned_to_id is not None:
        _lock_and_validate_assignee(db, lead_data.assigned_to_id)

    now = datetime.now(timezone.utc)
    closed_at = now if lead_data.status in CLOSED_STATUSES else None

    lead = Lead(
        title=lead_data.title,
        description=lead_data.description,
        company_id=lead_data.company_id,
        primary_contact_id=lead_data.primary_contact_id,
        status=lead_data.status,
        priority=lead_data.priority,
        source=lead_data.source,
        estimated_budget=lead_data.estimated_budget,
        currency=lead_data.currency,
        assigned_to_id=lead_data.assigned_to_id,
        created_by_id=access_context.user.id,
        next_follow_up_at=lead_data.next_follow_up_at,
        close_reason=lead_data.close_reason,
        closed_at=closed_at,
        is_archived=False,
    )
    db.add(lead)
    db.flush()

    metadata: dict[str, Any] = {"status": str(lead.status)}
    if lead.assigned_to_id is not None:
        metadata["assigned_to_id"] = str(lead.assigned_to_id)

    _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=LeadActivityType.LEAD_CREATED,
        summary=f"Lead created: {lead.title}",
        metadata_json=metadata,
        occurred_at=now,
    )

    _commit_and_refresh(db, lead)
    return lead


def list_leads(
    db: Session,
    access_context: AccessContext,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    status_filter: LeadStatus | None = None,
    priority: LeadPriority | None = None,
    source: LeadSource | None = None,
    assigned_to_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    primary_contact_id: uuid.UUID | None = None,
    is_archived: bool | None = False,
) -> tuple[list[Lead], int]:
    """List leads visible to the caller with pagination, search, and filters."""
    filters = [lead_access_filter(access_context, Permission.LEADS_READ)]

    if search is not None:
        cleaned_search = search.strip()
        if cleaned_search:
            pattern = f"%{escape_like_pattern(cleaned_search)}%"
            filters.append(
                or_(
                    Lead.title.ilike(pattern, escape="\\"),
                    Lead.description.ilike(pattern, escape="\\"),
                )
            )
    if status_filter is not None:
        filters.append(Lead.status == status_filter)
    if priority is not None:
        filters.append(Lead.priority == priority)
    if source is not None:
        filters.append(Lead.source == source)
    if assigned_to_id is not None:
        filters.append(Lead.assigned_to_id == assigned_to_id)
    if company_id is not None:
        filters.append(Lead.company_id == company_id)
    if primary_contact_id is not None:
        filters.append(Lead.primary_contact_id == primary_contact_id)
    if is_archived is not None:
        filters.append(Lead.is_archived.is_(is_archived))

    total = int(
        db.execute(select(func.count()).select_from(Lead).where(*filters)).scalar_one()
    )

    offset = (page - 1) * page_size
    items = list(
        db.execute(
            select(Lead)
            .where(*filters)
            .order_by(Lead.created_at.desc(), Lead.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return items, total


def get_lead_by_id(
    db: Session,
    lead_id: uuid.UUID,
    access_context: AccessContext,
) -> Lead:
    """Retrieve a lead visible to the caller or raise LeadNotFoundError."""
    lead = db.execute(
        select(Lead).where(
            Lead.id == lead_id,
            lead_access_filter(access_context, Permission.LEADS_READ),
        )
    ).scalar_one_or_none()
    if lead is None:
        raise LeadNotFoundError("Lead not found.")
    return lead


def update_lead(
    db: Session,
    lead_id: uuid.UUID,
    update_data: LeadUpdateRequest,
    access_context: AccessContext,
) -> Lead:
    """Update editable metadata on an active lead and append an audit activity."""
    lead = _lock_accessible_lead(db, lead_id, access_context, Permission.LEADS_UPDATE)
    if lead.is_archived:
        raise LeadArchivedError("Archived leads cannot be updated.")

    fields_set = update_data.model_fields_set
    effective_company_id = (
        update_data.company_id if "company_id" in fields_set else lead.company_id
    )
    effective_contact_id = (
        update_data.primary_contact_id
        if "primary_contact_id" in fields_set
        else lead.primary_contact_id
    )
    company_changed = (
        "company_id" in fields_set and update_data.company_id != lead.company_id
    )
    contact_changed = (
        "primary_contact_id" in fields_set
        and update_data.primary_contact_id != lead.primary_contact_id
    )

    _resolve_and_lock_company_and_contact(
        db,
        access_context=access_context,
        permission=Permission.LEADS_UPDATE,
        company_id=effective_company_id,
        primary_contact_id=effective_contact_id,
        company_changed=company_changed,
        contact_changed=contact_changed,
    )

    changed_fields: list[str] = []
    for field_name in (
        "title",
        "description",
        "company_id",
        "primary_contact_id",
        "priority",
        "source",
        "estimated_budget",
        "currency",
        "next_follow_up_at",
    ):
        if field_name in fields_set:
            new_value = getattr(update_data, field_name)
            if getattr(lead, field_name) != new_value:
                setattr(lead, field_name, new_value)
                changed_fields.append(field_name)

    if not changed_fields:
        return lead

    _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=LeadActivityType.LEAD_UPDATED,
        summary="Lead details updated",
        metadata_json={"changed_fields": changed_fields},
    )
    _commit_and_refresh(db, lead)
    return lead


def assign_lead(
    db: Session,
    lead_id: uuid.UUID,
    assign_data: LeadAssignRequest,
    access_context: AccessContext,
) -> Lead:
    """Assign or unassign a lead owner inside a row-locked transaction."""
    lead = _lock_accessible_lead(db, lead_id, access_context, Permission.LEADS_ASSIGN)
    if lead.is_archived:
        raise LeadArchivedError("Archived leads cannot be assigned.")

    if lead.assigned_to_id == assign_data.assigned_to_id:
        return lead

    if assign_data.assigned_to_id is not None:
        _lock_and_validate_assignee(db, assign_data.assigned_to_id)

    previous_assignee_id = lead.assigned_to_id
    lead.assigned_to_id = assign_data.assigned_to_id

    summary = (
        "Lead unassigned"
        if assign_data.assigned_to_id is None
        else "Lead assigned to owner"
    )
    _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=LeadActivityType.ASSIGNMENT_CHANGED,
        summary=summary,
        metadata_json={
            "previous_assigned_to_id": (
                str(previous_assignee_id) if previous_assignee_id is not None else None
            ),
            "new_assigned_to_id": (
                str(assign_data.assigned_to_id)
                if assign_data.assigned_to_id is not None
                else None
            ),
        },
    )
    _commit_and_refresh(db, lead)
    return lead


def transition_lead_status(
    db: Session,
    lead_id: uuid.UUID,
    status_data: LeadStatusUpdateRequest,
    access_context: AccessContext,
) -> Lead:
    """Transition a lead's status according to LEAD_STATUS_TRANSITIONS."""
    lead = _lock_accessible_lead(
        db,
        lead_id,
        access_context,
        Permission.LEADS_TRANSITION_STATUS,
    )
    if lead.is_archived:
        raise LeadArchivedError("Archived leads cannot change status.")

    previous_status = LeadStatus(lead.status)
    target_status = LeadStatus(status_data.status)
    if previous_status == target_status:
        raise InvalidLeadStatusTransitionError(
            f"Lead is already in status '{target_status}'."
        )
    if not is_transition_allowed(previous_status, target_status):
        raise InvalidLeadStatusTransitionError(
            f"Transition from '{previous_status}' to '{target_status}' is not allowed."
        )

    now = datetime.now(timezone.utc)
    lead.status = target_status
    if target_status in CLOSED_STATUSES:
        lead.closed_at = now
        lead.close_reason = status_data.close_reason
    else:
        lead.closed_at = None
        lead.close_reason = None

    metadata: dict[str, Any] = {
        "from_status": str(previous_status),
        "to_status": str(target_status),
    }
    if lead.close_reason is not None:
        metadata["close_reason"] = lead.close_reason

    _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=LeadActivityType.STATUS_CHANGED,
        summary=f"Status changed from {previous_status} to {target_status}",
        metadata_json=metadata,
        occurred_at=now,
    )
    _commit_and_refresh(db, lead)
    return lead


def archive_lead(
    db: Session,
    lead_id: uuid.UUID,
    access_context: AccessContext,
) -> Lead:
    """Soft-archive a lead idempotently while preserving its activity history."""
    lead = _lock_accessible_lead(db, lead_id, access_context, Permission.LEADS_ARCHIVE)
    if lead.is_archived:
        return lead

    lead.is_archived = True
    _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=LeadActivityType.LEAD_ARCHIVED,
        summary="Lead archived",
    )
    _commit_and_refresh(db, lead)
    return lead


def list_lead_activities(
    db: Session,
    lead_id: uuid.UUID,
    access_context: AccessContext,
    *,
    page: int = 1,
    page_size: int = 20,
    activity_type: LeadActivityType | None = None,
    sort_order: Literal["asc", "desc"] = "asc",
) -> tuple[list[LeadActivity], int]:
    """List paginated chronological activity history for an accessible lead."""
    lead_exists = db.execute(
        select(Lead.id).where(
            Lead.id == lead_id,
            lead_access_filter(access_context, Permission.LEAD_ACTIVITIES_READ),
        )
    ).scalar_one_or_none()
    if lead_exists is None:
        raise LeadNotFoundError("Lead not found.")

    filters = [LeadActivity.lead_id == lead_id]
    if activity_type is not None:
        filters.append(LeadActivity.activity_type == activity_type)

    total = int(
        db.execute(
            select(func.count()).select_from(LeadActivity).where(*filters)
        ).scalar_one()
    )

    if sort_order == "desc":
        ordering = (
            LeadActivity.occurred_at.desc(),
            LeadActivity.created_at.desc(),
            LeadActivity.id.asc(),
        )
    else:
        ordering = (
            LeadActivity.occurred_at.asc(),
            LeadActivity.created_at.asc(),
            LeadActivity.id.asc(),
        )

    offset = (page - 1) * page_size
    items = list(
        db.execute(
            select(LeadActivity)
            .where(*filters)
            .order_by(*ordering)
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return items, total


def create_lead_activity(
    db: Session,
    lead_id: uuid.UUID,
    activity_data: LeadActivityCreateRequest,
    access_context: AccessContext,
) -> LeadActivity:
    """Append an activity to an active lead and synchronize Lead.last_activity_at."""
    lead = _lock_accessible_lead(
        db,
        lead_id,
        access_context,
        Permission.LEAD_ACTIVITIES_CREATE,
    )
    if lead.is_archived:
        raise LeadArchivedError("Archived leads cannot receive new activities.")

    activity = _record_lead_activity(
        db,
        lead,
        actor_id=access_context.user.id,
        activity_type=activity_data.activity_type,
        summary=activity_data.summary,
        details=activity_data.details,
        metadata_json=activity_data.metadata_json,
        occurred_at=activity_data.occurred_at,
    )
    _commit_and_refresh(db, activity)
    return activity
