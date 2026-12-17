import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import UserSession
from app.modules.auth.schemas import LoginRequest, RefreshTokenRequest, TokenResponse
from app.modules.users.models import User

MAX_USER_AGENT_LENGTH = 512
MAX_IP_ADDRESS_LENGTH = 45

# Used only to equalize Argon2id verification timing when an email does not exist.
_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$7ppqtBjB4Bq//bquHOLf6Q$"
    "NbLqDkqx5ZAOmCY2VO9RHfDqvzOlQZyX5G6KxRuqdUM"
)


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid or the account is inactive."""


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token is unknown, expired, revoked, or reused."""


def _normalize_optional_metadata(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return stripped[:max_length]


def _build_user_session(
    *,
    user_id: uuid.UUID,
    token_family_id: uuid.UUID,
    refresh_token_hash: str,
    expires_at: datetime,
    user_agent: str | None,
    ip_address: str | None,
) -> UserSession:
    return UserSession(
        user_id=user_id,
        token_family_id=token_family_id,
        refresh_token_hash=refresh_token_hash,
        expires_at=expires_at,
        user_agent=_normalize_optional_metadata(user_agent, MAX_USER_AGENT_LENGTH),
        ip_address=_normalize_optional_metadata(ip_address, MAX_IP_ADDRESS_LENGTH),
    )


def _build_token_response(access_token: str, raw_refresh_token: str) -> TokenResponse:
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def _revoke_token_family(
    db: Session,
    token_family_id: uuid.UUID,
    revoked_at: datetime,
) -> None:
    try:
        db.execute(
            update(UserSession)
            .where(
                UserSession.token_family_id == token_family_id,
                UserSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=revoked_at,
                revoked_reason="token_reuse_detected",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise


def login_user(
    db: Session,
    login_data: LoginRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, TokenResponse]:
    """Authenticate an active internal user and issue access and refresh tokens."""
    statement = select(User).where(User.email == login_data.email)
    user = db.execute(statement).scalar_one_or_none()

    plain_password = login_data.password.get_secret_value()
    if user is None:
        verify_password(plain_password, _DUMMY_PASSWORD_HASH)
        raise InvalidCredentialsError("Invalid email or password.")

    is_password_valid = verify_password(plain_password, user.password_hash)
    if not is_password_valid or not user.is_active:
        raise InvalidCredentialsError("Invalid email or password.")

    raw_refresh_token = generate_refresh_token()
    refresh_token_hash = hash_refresh_token(raw_refresh_token)
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    user_session = _build_user_session(
        user_id=user.id,
        token_family_id=uuid.uuid4(),
        refresh_token_hash=refresh_token_hash,
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    try:
        db.add(user_session)
        db.flush()
        access_token = create_access_token(user.id, user_session.id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return user, _build_token_response(access_token, raw_refresh_token)


def refresh_user_session(
    db: Session,
    refresh_data: RefreshTokenRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    """Validate and atomically rotate a refresh token, revoking reused families."""
    try:
        token_hash = hash_refresh_token(refresh_data.refresh_token.get_secret_value())
    except ValueError:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.") from None

    session_stmt = (
        select(UserSession)
        .where(UserSession.refresh_token_hash == token_hash)
        .with_for_update()
    )
    current_session = db.execute(session_stmt).scalar_one_or_none()
    if current_session is None:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    now = datetime.now(timezone.utc)
    if (
        current_session.revoked_at is not None
        or current_session.replaced_by_session_id is not None
    ):
        _revoke_token_family(
            db=db,
            token_family_id=current_session.token_family_id,
            revoked_at=now,
        )
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    if current_session.expires_at <= now:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    user = db.execute(
        select(User).where(User.id == current_session.user_id)
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    new_raw_refresh_token = generate_refresh_token()
    new_refresh_token_hash = hash_refresh_token(new_raw_refresh_token)
    new_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    new_session = _build_user_session(
        user_id=user.id,
        token_family_id=current_session.token_family_id,
        refresh_token_hash=new_refresh_token_hash,
        expires_at=new_expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    try:
        db.add(new_session)
        db.flush()
        access_token = create_access_token(user.id, new_session.id)
        current_session.last_used_at = now
        current_session.revoked_at = now
        current_session.revoked_reason = "rotated"
        current_session.replaced_by_session_id = new_session.id
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _build_token_response(access_token, new_raw_refresh_token)


def logout_user_session(
    db: Session,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Revoke only the current session for the authenticated user."""
    now = datetime.now(timezone.utc)
    statement = (
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(
            revoked_at=now,
            revoked_reason="logout",
        )
    )

    try:
        db.execute(statement)
        db.commit()
    except Exception:
        db.rollback()
        raise
