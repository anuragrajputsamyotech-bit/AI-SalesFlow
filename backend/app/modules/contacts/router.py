import math
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import AccessContext, Permission
from app.db.database import get_db
from app.modules.auth.dependencies import require_permissions
from app.modules.contacts.schemas import (
    ContactCreateRequest,
    ContactListResponse,
    ContactResponse,
    ContactUpdateRequest,
)
from app.modules.contacts.service import (
    ArchivedCompanyAssignmentError,
    CompanyReferenceNotFoundError,
    ContactArchivedError,
    ContactCompanyLeadConflictError,
    ContactNotFoundError,
    DuplicateContactEmailError,
    DuplicatePrimaryContactError,
    PrimaryContactCompanyRequiredError,
    archive_contact,
    create_contact,
    get_contact_by_id,
    list_contacts,
    update_contact,
)

router = APIRouter(prefix="/contacts", tags=["Contacts"])


@router.post(
    "",
    response_model=ContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_contact_endpoint(
    contact_data: ContactCreateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.CONTACTS_CREATE)
    ),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Create a new CRM contact."""
    try:
        contact = create_contact(
            db=db,
            contact_data=contact_data,
            access_context=access_context,
        )
    except CompanyReferenceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (
        ArchivedCompanyAssignmentError,
        DuplicateContactEmailError,
        DuplicatePrimaryContactError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return ContactResponse.model_validate(contact)


@router.get(
    "",
    response_model=ContactListResponse,
    status_code=status.HTTP_200_OK,
)
def list_contacts_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    company_id: UUID | None = Query(default=None),
    is_primary: bool | None = Query(default=None),
    is_archived: bool | None = Query(default=False),
    access_context: AccessContext = Depends(
        require_permissions(Permission.CONTACTS_READ)
    ),
    db: Session = Depends(get_db),
) -> ContactListResponse:
    """List contacts visible to the authenticated user."""
    items, total = list_contacts(
        db=db,
        access_context=access_context,
        page=page,
        page_size=page_size,
        search=search,
        company_id=company_id,
        is_primary=is_primary,
        is_archived=is_archived,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ContactListResponse(
        items=[ContactResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{contact_id}",
    response_model=ContactResponse,
    status_code=status.HTTP_200_OK,
)
def get_contact_endpoint(
    contact_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.CONTACTS_READ)
    ),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Retrieve a single contact visible to the authenticated user."""
    try:
        contact = get_contact_by_id(
            db=db,
            contact_id=contact_id,
            access_context=access_context,
        )
    except ContactNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return ContactResponse.model_validate(contact)


@router.patch(
    "/{contact_id}",
    response_model=ContactResponse,
    status_code=status.HTTP_200_OK,
)
def update_contact_endpoint(
    contact_id: UUID,
    update_data: ContactUpdateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.CONTACTS_UPDATE)
    ),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Update editable fields on an existing contact."""
    try:
        contact = update_contact(
            db=db,
            contact_id=contact_id,
            update_data=update_data,
            access_context=access_context,
        )
    except (ContactNotFoundError, CompanyReferenceNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except PrimaryContactCompanyRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    except (
        ArchivedCompanyAssignmentError,
        DuplicateContactEmailError,
        DuplicatePrimaryContactError,
        ContactArchivedError,
        ContactCompanyLeadConflictError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return ContactResponse.model_validate(contact)


@router.patch(
    "/{contact_id}/archive",
    response_model=ContactResponse,
    status_code=status.HTTP_200_OK,
)
def archive_contact_endpoint(
    contact_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.CONTACTS_ARCHIVE)
    ),
    db: Session = Depends(get_db),
) -> ContactResponse:
    """Soft-archive a contact without deleting historical records."""
    try:
        contact = archive_contact(
            db=db,
            contact_id=contact_id,
            access_context=access_context,
        )
    except ContactNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return ContactResponse.model_validate(contact)
