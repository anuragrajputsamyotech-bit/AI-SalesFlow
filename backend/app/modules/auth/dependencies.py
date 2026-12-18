from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import (
    AccessContext,
    AccessScope,
    Permission,
    resolve_access_context,
)
from app.core.security import decode_access_token
from app.db.database import get_db
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate a Bearer JWT access token against an active user and session."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
        or not credentials.credentials.strip()
    ):
        raise _credentials_exception()

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise _credentials_exception() from None

    user_id = UUID(payload["sub"])
    session_id = UUID(payload["sid"])
    now = datetime.now(timezone.utc)

    statement = (
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    user = db.execute(statement).scalar_one_or_none()
    if user is None:
        raise _credentials_exception()

    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Create a reusable FastAPI dependency enforcing user role membership."""
    if not allowed_roles:
        raise ValueError("require_roles requires at least one allowed role.")
    allowed = frozenset(UserRole(role) for role in allowed_roles)

    def _role_dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions.",
            )
        return current_user

    return _role_dependency


def get_access_context(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessContext:
    """Resolve authenticated user's permissions and record scopes once per request."""
    return resolve_access_context(current_user, db=db)


def _build_permission_dependency(
    permissions: tuple[Permission, ...],
    *,
    require_all: bool,
    minimum_scope: AccessScope | None,
) -> Callable[..., AccessContext]:
    if not permissions:
        raise ValueError("At least one permission must be specified.")
    target_permissions = tuple(dict.fromkeys(Permission(perm) for perm in permissions))
    target_scope = AccessScope(minimum_scope) if minimum_scope is not None else None

    def _permission_dependency(
        access_context: AccessContext = Depends(get_access_context),
    ) -> AccessContext:
        check = all if require_all else any
        if not check(
            access_context.has_permission(perm, minimum_scope=target_scope)
            for perm in target_permissions
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions.",
            )
        return access_context

    return _permission_dependency


def require_permissions(
    *required_permissions: Permission,
    minimum_scope: AccessScope | None = None,
) -> Callable[..., AccessContext]:
    """Create a FastAPI dependency requiring all specified permissions."""
    return _build_permission_dependency(
        required_permissions,
        require_all=True,
        minimum_scope=minimum_scope,
    )


def require_any_permission(
    *accepted_permissions: Permission,
    minimum_scope: AccessScope | None = None,
) -> Callable[..., AccessContext]:
    """Create a FastAPI dependency requiring at least one specified permission."""
    return _build_permission_dependency(
        accepted_permissions,
        require_all=False,
        minimum_scope=minimum_scope,
    )
