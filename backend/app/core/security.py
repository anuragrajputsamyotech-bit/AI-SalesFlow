import hashlib
import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import ALLOWED_JWT_ALGORITHM, settings

MAX_PASSWORD_LENGTH = 128
ACCESS_TOKEN_TYPE = "access"
REQUIRED_ACCESS_CLAIMS = ["exp", "iat", "sub", "sid", "jti", "type"]
MAX_NUMERIC_DATE = 253_402_300_799  # 9999-12-31T23:59:59Z

password_hash = PasswordHash.recommended()


def _validate_password_for_hashing(password: str) -> None:
    """Validate password type and length bounds before hashing."""
    if not isinstance(password, str):
        raise TypeError("Password must be a string.")
    if not password:
        raise ValueError("Password must not be empty.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        )


def _is_valid_verify_input(plain_password: str, hashed_password: str) -> bool:
    """Validate argument types and safe bounds before password verification."""
    if not isinstance(plain_password, str):
        raise TypeError("Password must be a string.")
    if not isinstance(hashed_password, str):
        raise TypeError("Hashed password must be a string.")
    return bool(
        plain_password
        and len(plain_password) <= MAX_PASSWORD_LENGTH
        and hashed_password
    )


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    _validate_password_for_hashing(password)
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored password hash."""
    if not _is_valid_verify_input(plain_password, hashed_password):
        return False
    try:
        return password_hash.verify(plain_password, hashed_password)
    except UnknownHashError:
        return False


def verify_and_update_password(
    plain_password: str,
    hashed_password: str,
) -> tuple[bool, str | None]:
    """Verify a plaintext password and return a refreshed hash if parameters changed."""
    if not _is_valid_verify_input(plain_password, hashed_password):
        return False, None
    try:
        return password_hash.verify_and_update(plain_password, hashed_password)
    except UnknownHashError:
        return False, None


def create_access_token(user_id: UUID, session_id: UUID) -> str:
    """Create a short-lived HS256 JWT access token bound to a user and session."""
    if not isinstance(user_id, UUID):
        raise TypeError("user_id must be a UUID.")
    if not isinstance(session_id, UUID):
        raise TypeError("session_id must be a UUID.")

    if settings.ALGORITHM != ALLOWED_JWT_ALGORITHM:
        raise ValueError(f"Unsupported JWT algorithm: {settings.ALGORITHM}")

    secret_key = settings.get_jwt_secret_key()
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid.uuid4()),
        "iat": issued_at,
        "exp": expires_at,
        "type": ACCESS_TOKEN_TYPE,
    }
    return jwt.encode(payload, secret_key, algorithm=ALLOWED_JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an HS256 JWT access token and its required claims."""
    if not isinstance(token, str):
        raise TypeError("Token must be a string.")
    if not token or not token.strip():
        raise jwt.InvalidTokenError("Access token must not be empty.")

    if settings.ALGORITHM != ALLOWED_JWT_ALGORITHM:
        raise ValueError(f"Unsupported JWT algorithm: {settings.ALGORITHM}")

    secret_key = settings.get_jwt_secret_key()
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[ALLOWED_JWT_ALGORITHM],
            options={"require": REQUIRED_ACCESS_CLAIMS},
        )
    except (TypeError, OverflowError) as exc:
        raise jwt.DecodeError("Malformed token NumericDate claim.") from exc

    if not isinstance(payload, dict):
        raise jwt.DecodeError("Token payload must be a JSON object.")

    for numeric_claim in ("iat", "exp"):
        claim_value = payload.get(numeric_claim)
        if isinstance(claim_value, bool) or not isinstance(claim_value, (int, float)):
            raise jwt.DecodeError(
                f"Invalid NumericDate format for '{numeric_claim}' claim."
            )
        if isinstance(claim_value, float) and not math.isfinite(claim_value):
            raise jwt.DecodeError(
                f"Invalid NumericDate format for '{numeric_claim}' claim."
            )
        if claim_value > MAX_NUMERIC_DATE:
            raise jwt.DecodeError(
                f"NumericDate '{numeric_claim}' claim is out of range."
            )

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise jwt.InvalidTokenError("Invalid token type.")

    for claim_name in ("sub", "sid", "jti"):
        claim_value = payload.get(claim_name)
        if not isinstance(claim_value, str):
            raise jwt.InvalidTokenError(f"Invalid '{claim_name}' claim.")
        try:
            UUID(claim_value)
        except ValueError:
            raise jwt.InvalidTokenError(
                f"Invalid UUID format for '{claim_name}' claim."
            ) from None

    return payload


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Hash an opaque refresh token using SHA-256 for server-side storage."""
    if not isinstance(token, str):
        raise TypeError("Refresh token must be a string.")
    if not token or not token.strip():
        raise ValueError("Refresh token must not be empty.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
