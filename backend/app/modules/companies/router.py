import math
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.enums import CompanySize
from app.core.permissions import AccessContext, Permission
from app.db.database import get_db
from app.modules.auth.dependencies import require_permissions
from app.modules.companies.schemas import (
    CompanyCreateRequest,
    CompanyListResponse,
    CompanyResponse,
    CompanyUpdateRequest,
)
from app.modules.companies.service import (
    CompanyArchivedError,
    CompanyNotFoundError,
    DuplicateCompanyDomainError,
    archive_company,
    create_company,
    get_company_by_id,
    list_companies,
    update_company,
)

router = APIRouter(prefix="/companies", tags=["Companies"])


@router.post(
    "",
    response_model=CompanyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_company_endpoint(
    company_data: CompanyCreateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.COMPANIES_CREATE)
    ),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Create a new CRM company."""
    try:
        company = create_company(
            db=db,
            company_data=company_data,
            access_context=access_context,
        )
    except DuplicateCompanyDomainError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return CompanyResponse.model_validate(company)


@router.get(
    "",
    response_model=CompanyListResponse,
    status_code=status.HTTP_200_OK,
)
def list_companies_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    company_size: CompanySize | None = Query(default=None),
    industry: str | None = Query(default=None, max_length=100),
    country: str | None = Query(default=None, max_length=100),
    is_archived: bool | None = Query(default=False),
    access_context: AccessContext = Depends(
        require_permissions(Permission.COMPANIES_READ)
    ),
    db: Session = Depends(get_db),
) -> CompanyListResponse:
    """List companies visible to the authenticated user."""
    items, total = list_companies(
        db=db,
        access_context=access_context,
        page=page,
        page_size=page_size,
        search=search,
        company_size=company_size,
        industry=industry,
        country=country,
        is_archived=is_archived,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return CompanyListResponse(
        items=[CompanyResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{company_id}",
    response_model=CompanyResponse,
    status_code=status.HTTP_200_OK,
)
def get_company_endpoint(
    company_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.COMPANIES_READ)
    ),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Retrieve a single company visible to the authenticated user."""
    try:
        company = get_company_by_id(
            db=db,
            company_id=company_id,
            access_context=access_context,
        )
    except CompanyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return CompanyResponse.model_validate(company)


@router.patch(
    "/{company_id}",
    response_model=CompanyResponse,
    status_code=status.HTTP_200_OK,
)
def update_company_endpoint(
    company_id: UUID,
    update_data: CompanyUpdateRequest,
    access_context: AccessContext = Depends(
        require_permissions(Permission.COMPANIES_UPDATE)
    ),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Update editable fields on an existing company."""
    try:
        company = update_company(
            db=db,
            company_id=company_id,
            update_data=update_data,
            access_context=access_context,
        )
    except CompanyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (DuplicateCompanyDomainError, CompanyArchivedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return CompanyResponse.model_validate(company)


@router.patch(
    "/{company_id}/archive",
    response_model=CompanyResponse,
    status_code=status.HTTP_200_OK,
)
def archive_company_endpoint(
    company_id: UUID,
    access_context: AccessContext = Depends(
        require_permissions(Permission.COMPANIES_ARCHIVE)
    ),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Soft-archive a company without deleting historical records."""
    try:
        company = archive_company(
            db=db,
            company_id=company_id,
            access_context=access_context,
        )
    except CompanyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return CompanyResponse.model_validate(company)
