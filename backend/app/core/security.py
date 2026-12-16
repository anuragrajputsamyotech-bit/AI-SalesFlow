from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

MAX_PASSWORD_LENGTH = 128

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
