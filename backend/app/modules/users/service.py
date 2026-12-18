import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import (
    UserCreateRequest,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)

EXPECTED_EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


class UserNotFoundError(Exception):
    """Raised when the requested user record does not exist."""


class DuplicateEmailError(Exception):
    """Raised when an email address is already registered to another user."""


class CannotDeactivateSelfError(Exception):
    """Raised when an Admin attempts to deactivate their own account."""


class LastActiveAdminError(Exception):
    """Raised when an operation would remove the last active Admin account."""


def _is_unique_email_violation(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate != "23505":
        return False

    diag = getattr(orig, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None)
    if constraint_name is not None:
        return constraint_name == EXPECTED_EMAIL_UNIQUE_CONSTRAINT

    message = str(orig or exc).lower()
    return EXPECTED_EMAIL_UNIQUE_CONSTRAINT in message


def _lock_active_admins(
    db: Session,
    *,
    include_user_id: uuid.UUID | None = None,
) -> list[User]:
    """Lock active Admin rows (and optional target user) in deterministic ID order."""
    active_admin_filter = and_(
        User.role == UserRole.ADMIN,
        User.is_active.is_(True),
    )
    where_clause = (
        or_(User.id == include_user_id, active_admin_filter)
        if include_user_id is not None
        else active_admin_filter
    )
    statement = (
        select(User)
        .where(where_clause)
        .order_by(User.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(db.execute(statement).scalars().all())


def _lock_user_for_update(db: Session, user_id: uuid.UUID) -> User | None:
    statement = (
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return db.execute(statement).scalar_one_or_none()


def _is_sole_active_admin(active_admins: list[User], target_id: uuid.UUID) -> bool:
    return len(active_admins) <= 1 and any(admin.id == target_id for admin in active_admins)


def _escape_like_pattern(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def create_user(db: Session, user_data: UserCreateRequest) -> User:
    """Create a new Sales Manager or Sales Executive account."""
    existing = db.execute(
        select(User).where(User.email == user_data.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise DuplicateEmailError("A user with this email already exists.")

    password_hash = hash_password(user_data.password.get_secret_value())
    new_user = User(
        full_name=user_data.full_name,
        email=user_data.email,
        password_hash=password_hash,
        role=UserRole(user_data.role),
        is_active=True,
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_email_violation(exc):
            raise DuplicateEmailError("A user with this email already exists.") from None
        raise
    except Exception:
        db.rollback()
        raise

    return new_user


def list_users(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
) -> tuple[list[User], int]:
    """Return a paginated, filtered list of users and the total matching count."""
    filters = []
    if search is not None:
        cleaned_search = search.strip()
        if cleaned_search:
            pattern = f"%{_escape_like_pattern(cleaned_search)}%"
            filters.append(
                or_(
                    User.full_name.ilike(pattern, escape="\\"),
                    User.email.ilike(pattern, escape="\\"),
                )
            )
    if role is not None:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    count_stmt = select(func.count()).select_from(User).where(*filters)
    total = int(db.execute(count_stmt).scalar_one())

    offset = (page - 1) * page_size
    items_stmt = (
        select(User)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id.asc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return items, total


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User:
    """Retrieve a user by ID or raise UserNotFoundError."""
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise UserNotFoundError("User not found.")
    return user


def update_user(
    db: Session,
    user_id: uuid.UUID,
    update_data: UserUpdateRequest,
) -> User:
    """Update a user's full name, email, or role while preserving Admin safeguards."""
    if update_data.role is not None:
        locked_users = _lock_active_admins(db, include_user_id=user_id)
        user = next((candidate for candidate in locked_users if candidate.id == user_id), None)
        if user is None:
            raise UserNotFoundError("User not found.")

        active_admins = [
            candidate
            for candidate in locked_users
            if candidate.role == UserRole.ADMIN and candidate.is_active
        ]
        if (
            update_data.role != UserRole.ADMIN
            and user.role == UserRole.ADMIN
            and user.is_active
            and _is_sole_active_admin(active_admins, user.id)
        ):
            raise LastActiveAdminError(
                "Cannot change role of the last active administrator."
            )
    else:
        user = _lock_user_for_update(db, user_id)
        if user is None:
            raise UserNotFoundError("User not found.")

    if update_data.email is not None and update_data.email != user.email:
        duplicate = db.execute(
            select(User).where(User.email == update_data.email, User.id != user_id)
        ).scalar_one_or_none()
        if duplicate is not None:
            raise DuplicateEmailError("A user with this email already exists.")
        user.email = update_data.email

    if update_data.full_name is not None:
        user.full_name = update_data.full_name

    if update_data.role is not None:
        user.role = update_data.role

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_email_violation(exc):
            raise DuplicateEmailError("A user with this email already exists.") from None
        raise
    except Exception:
        db.rollback()
        raise

    return user


def update_user_status(
    db: Session,
    user_id: uuid.UUID,
    status_data: UserStatusUpdateRequest,
    acting_admin_id: uuid.UUID,
) -> User:
    """Activate or deactivate a user while preventing self-lockout and last-Admin loss."""
    if not status_data.is_active:
        locked_users = _lock_active_admins(db, include_user_id=user_id)
        user = next((candidate for candidate in locked_users if candidate.id == user_id), None)
        if user is None:
            raise UserNotFoundError("User not found.")

        if user.id == acting_admin_id:
            raise CannotDeactivateSelfError(
                "Administrators cannot deactivate their own account."
            )

        active_admins = [
            candidate
            for candidate in locked_users
            if candidate.role == UserRole.ADMIN and candidate.is_active
        ]
        if (
            user.role == UserRole.ADMIN
            and user.is_active
            and _is_sole_active_admin(active_admins, user.id)
        ):
            raise LastActiveAdminError(
                "Cannot deactivate the last active administrator."
            )
    else:
        user = _lock_user_for_update(db, user_id)
        if user is None:
            raise UserNotFoundError("User not found.")

    user.is_active = status_data.is_active
    if not status_data.is_active:
        now = datetime.now(timezone.utc)
        db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=now,
                revoked_reason="user_deactivated",
            )
        )

    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise

    return user
