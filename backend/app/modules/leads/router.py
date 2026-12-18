import math
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi import status as http_status
from sqlalchemy.orm import Session

from app.core.enums import (
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.core.permissions import AccessContext, Permission
from app.db.database import get_db
from app.modules.auth.dependencies import require_permissions
from app.modules.leads.schemas import (
    LeadActivityCreateRequest,
    LeadActivityListResponse,
    LeadActivityResponse,
    LeadAssignRequest,
    LeadCreateRequest,
    LeadListResponse,
    LeadResponse,
    LeadStatusUpdateRequest,
    LeadUpdateRequest,
)
from app.modules.leads.service import (
    ArchivedCompanyReferenceError,
    ArchivedContactReferenceError,
    IneligibleLeadAssigneeError,
    InsufficientLeadPermissionError,
    InvalidLeadStatusTransitionError,
    LeadArchivedError,
    LeadAssigneeNotFoundError,
    LeadCompanyContactMismatchError,
    LeadCompanyNotFoundError,
    LeadContactNotFoundError,
    LeadNotFoundError,
    archive_lead,
    assign_lead,
    create_lead,
    create_lead_activity,
    get_lead_by_id,
    list_lead_activities,
    list_leads,
    transition_lead_status,
    update_lead,
)

router = APIRouter(prefix="/leads", tags=["Leads"])


@router.post(
    "",
    response_model=LeadResponse,
    status_code=http_status.HTTP_201_CREATED,
)
def create_lead_endpoint(
    lead_data: LeadCreateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_CREATE)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Create a new CRM sales lead and its initial audit activity."""
    try:
        lead = create_lead(
            db=db,
            lead_data=lead_data,
            access_context=access_context,
        )
    except InsufficientLeadPermissionError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None
    except (
        LeadCompanyNotFoundError,
        LeadContactNotFoundError,
        LeadAssigneeNotFoundError,
    ) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (
        ArchivedCompanyReferenceError,
        ArchivedContactReferenceError,
        LeadCompanyContactMismatchError,
        InvalidLeadStatusTransitionError,
        IneligibleLeadAssigneeError,
    ) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.get(
    "",
    response_model=LeadListResponse,
    status_code=http_status.HTTP_200_OK,
)
def list_leads_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    status: LeadStatus | None = Query(default=None),
    priority: LeadPriority | None = Query(default=None),
    source: LeadSource | None = Query(default=None),
    assigned_to_id: UUID | None = Query(default=None),
    company_id: UUID | None = Query(default=None),
    primary_contact_id: UUID | None = Query(default=None),
    is_archived: bool | None = Query(default=False),
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_READ)
    ),
    db: Session = Depends(get_db),
) -> LeadListResponse:
    """List sales leads visible to the authenticated user."""
    items, total = list_leads(
        db=db,
        access_context=access_context,
        page=page,
        page_size=page_size,
        search=search,
        status_filter=status,
        priority=priority,
        source=source,
        assigned_to_id=assigned_to_id,
        company_id=company_id,
        primary_contact_id=primary_contact_id,
        is_archived=is_archived,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return LeadListResponse(
        items=[LeadResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=http_status.HTTP_200_OK,
)
def get_lead_endpoint(
    lead_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_READ)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Retrieve a single lead visible to the authenticated user."""
    try:
        lead = get_lead_by_id(
            db=db,
            lead_id=lead_id,
            access_context=access_context,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.patch(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=http_status.HTTP_200_OK,
)
def update_lead_endpoint(
    lead_id: UUID,
    update_data: LeadUpdateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_UPDATE)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Update editable metadata fields on an active lead."""
    try:
        lead = update_lead(
            db=db,
            lead_id=lead_id,
            update_data=update_data,
            access_context=access_context,
        )
    except (
        LeadNotFoundError,
        LeadCompanyNotFoundError,
        LeadContactNotFoundError,
    ) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (
        LeadArchivedError,
        ArchivedCompanyReferenceError,
        ArchivedContactReferenceError,
        LeadCompanyContactMismatchError,
    ) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.patch(
    "/{lead_id}/archive",
    response_model=LeadResponse,
    status_code=http_status.HTTP_200_OK,
)
def archive_lead_endpoint(
    lead_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_ARCHIVE)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Soft-archive a lead while preserving its audit activity history."""
    try:
        lead = archive_lead(
            db=db,
            lead_id=lead_id,
            access_context=access_context,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.patch(
    "/{lead_id}/assign",
    response_model=LeadResponse,
    status_code=http_status.HTTP_200_OK,
)
def assign_lead_endpoint(
    lead_id: UUID,
    assign_data: LeadAssignRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_ASSIGN)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Assign or unassign a lead owner."""
    try:
        lead = assign_lead(
            db=db,
            lead_id=lead_id,
            assign_data=assign_data,
            access_context=access_context,
        )
    except (LeadNotFoundError, LeadAssigneeNotFoundError) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (LeadArchivedError, IneligibleLeadAssigneeError) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.patch(
    "/{lead_id}/status",
    response_model=LeadResponse,
    status_code=http_status.HTTP_200_OK,
)
def transition_lead_status_endpoint(
    lead_id: UUID,
    status_data: LeadStatusUpdateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEADS_TRANSITION_STATUS)
    ),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Transition a lead's lifecycle status with workflow validation."""
    try:
        lead = transition_lead_status(
            db=db,
            lead_id=lead_id,
            status_data=status_data,
            access_context=access_context,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (LeadArchivedError, InvalidLeadStatusTransitionError) as exc:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return LeadResponse.model_validate(lead)


@router.get(
    "/{lead_id}/activities",
    response_model=LeadActivityListResponse,
    status_code=http_status.HTTP_200_OK,
)
def list_lead_activities_endpoint(
    lead_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    activity_type: LeadActivityType | None = Query(default=None),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEAD_ACTIVITIES_READ)
    ),
    db: Session = Depends(get_db),
) -> LeadActivityListResponse:
    """List append-only chronological activity history for a lead."""
    try:
        items, total = list_lead_activities(
            db=db,
            lead_id=lead_id,
            access_context=access_context,
            page=page,
            page_size=page_size,
            activity_type=activity_type,
            sort_order=sort_order,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return LeadActivityListResponse(
        items=[LeadActivityResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "/{lead_id}/activities",
    response_model=LeadActivityResponse,
    status_code=http_status.HTTP_201_CREATED,
)
def create_lead_activity_endpoint(
    lead_id: UUID,
    activity_data: LeadActivityCreateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.LEAD_ACTIVITIES_CREATE)
    ),
    db: Session = Depends(get_db),
) -> LeadActivityResponse:
    """Append a manual activity record to an active lead."""
    try:
        activity = create_lead_activity(
            db=db,
            lead_id=lead_id,
            activity_data=activity_data,
            access_context=access_context,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except LeadArchivedError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return LeadActivityResponse.model_validate(activity)
