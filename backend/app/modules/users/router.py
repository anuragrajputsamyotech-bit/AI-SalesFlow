import math
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import (
    UserCreateRequest,
    UserListResponse,
    UserManagementResponse,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.modules.users.service import (
    CannotDeactivateSelfError,
    DuplicateEmailError,
    LastActiveAdminError,
    UserNotFoundError,
    create_user,
    get_user_by_id,
    list_users,
    update_user,
    update_user_status,
)

router = APIRouter(prefix="/users", tags=["Users"])
require_admin = require_roles(UserRole.ADMIN)


@router.post(
    "",
    response_model=UserManagementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user_endpoint(
    user_data: UserCreateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserManagementResponse:
    """Create a Sales Manager or Sales Executive user (Admin only)."""
    try:
        user = create_user(db=db, user_data=user_data)
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return UserManagementResponse.model_validate(user)


@router.get(
    "",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
)
def list_users_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """List users with pagination, search, and role/status filters (Admin only)."""
    items, total = list_users(
        db=db,
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        is_active=is_active,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return UserListResponse(
        items=[UserManagementResponse.model_validate(user) for user in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{user_id}",
    response_model=UserManagementResponse,
    status_code=status.HTTP_200_OK,
)
def get_user_endpoint(
    user_id: UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserManagementResponse:
    """Fetch public details for a specific user (Admin only)."""
    try:
        user = get_user_by_id(db=db, user_id=user_id)
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None

    return UserManagementResponse.model_validate(user)


@router.patch(
    "/{user_id}",
    response_model=UserManagementResponse,
    status_code=status.HTTP_200_OK,
)
def update_user_endpoint(
    user_id: UUID,
    update_data: UserUpdateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserManagementResponse:
    """Update a user's full name, email, or role (Admin only)."""
    try:
        user = update_user(db=db, user_id=user_id, update_data=update_data)
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except (DuplicateEmailError, LastActiveAdminError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return UserManagementResponse.model_validate(user)


@router.patch(
    "/{user_id}/status",
    response_model=UserManagementResponse,
    status_code=status.HTTP_200_OK,
)
def update_user_status_endpoint(
    user_id: UUID,
    status_data: UserStatusUpdateRequest,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserManagementResponse:
    """Activate or deactivate a user account (Admin only)."""
    try:
        user = update_user_status(
            db=db,
            user_id=user_id,
            status_data=status_data,
            acting_admin_id=current_admin.id,
        )
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from None
    except CannotDeactivateSelfError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    except LastActiveAdminError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    return UserManagementResponse.model_validate(user)
