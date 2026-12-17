import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import UserSession
from app.modules.auth.schemas import LoginRequest, TokenResponse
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


def _normalize_optional_metadata(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return stripped[:max_length]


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

    user_session = UserSession(
        user_id=user.id,
        token_family_id=uuid.uuid4(),
        refresh_token_hash=refresh_token_hash,
        expires_at=expires_at,
        user_agent=_normalize_optional_metadata(user_agent, MAX_USER_AGENT_LENGTH),
        ip_address=_normalize_optional_metadata(ip_address, MAX_IP_ADDRESS_LENGTH),
    )

    try:
        db.add(user_session)
        db.flush()
        access_token = create_access_token(user.id, user_session.id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    token_response = TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return user, token_response
