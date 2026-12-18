import re

MAX_EMAIL_LENGTH = 255
_EMAIL_FORMAT_REGEX = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)


def normalize_and_validate_email(value: str) -> str:
    """Strip, lowercase, and validate email format without external dependencies."""
    normalized = value.strip().lower()
    if not normalized:
        raise ValueError("Email must not be empty.")
    if len(normalized) > MAX_EMAIL_LENGTH:
        raise ValueError(f"Email must not exceed {MAX_EMAIL_LENGTH} characters.")
    if not _EMAIL_FORMAT_REGEX.fullmatch(normalized):
        raise ValueError("Invalid email address format.")

    local_part, _, _ = normalized.partition("@")
    if (
        len(local_part) > 64
        or local_part.startswith(".")
        or local_part.endswith(".")
        or ".." in local_part
    ):
        raise ValueError("Invalid email address format.")

    return normalized
