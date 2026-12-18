import re
from datetime import datetime, timezone
from urllib.parse import urlparse

MAX_EMAIL_LENGTH = 255
MAX_DOMAIN_LENGTH = 255
MAX_PHONE_LENGTH = 32
_CURRENCY_CODE_REGEX = re.compile(r"^[A-Z]{3}$")
_EMAIL_FORMAT_REGEX = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
_DOMAIN_REGEX = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
_PHONE_ALLOWED_REGEX = re.compile(r"^[+0-9()\-\s.]{3,32}$")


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


def normalize_required_text(value: str, *, field_name: str, max_length: int) -> str:
    """Trim whitespace and enforce non-blank and length bounds."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must not exceed {max_length} characters.")
    return cleaned


def normalize_optional_text(
    value: str | None,
    *,
    field_name: str,
    max_length: int | None = None,
) -> str | None:
    """Trim optional text, converting blank strings to None."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if max_length is not None and len(cleaned) > max_length:
        raise ValueError(f"{field_name} must not exceed {max_length} characters.")
    return cleaned


def normalize_company_name(name: str) -> str:
    """Normalize a company name for canonical search and duplicate detection."""
    return " ".join(name.strip().split()).lower()


def normalize_and_validate_domain(value: str | None) -> str | None:
    """Trim, lowercase, and validate a bare domain name."""
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if len(cleaned) > MAX_DOMAIN_LENGTH:
        raise ValueError(f"Domain must not exceed {MAX_DOMAIN_LENGTH} characters.")
    if not _DOMAIN_REGEX.fullmatch(cleaned):
        raise ValueError("Domain must be a valid hostname (for example, acme.com).")
    return cleaned


def normalize_and_validate_url(
    value: str | None,
    *,
    field_name: str,
    max_length: int,
    require_linkedin: bool = False,
) -> str | None:
    """Trim and validate an HTTP/HTTPS URL, optionally restricting to LinkedIn."""
    cleaned = normalize_optional_text(value, field_name=field_name, max_length=max_length)
    if cleaned is None:
        return None
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError(
            f"{field_name} must not contain whitespace or control characters."
        )

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{field_name} must be a valid http or https URL.")

    hostname = (parsed.hostname or "").lower()
    if not hostname or ("." not in hostname and hostname != "localhost"):
        raise ValueError(f"{field_name} must contain a valid hostname.")

    if require_linkedin and hostname != "linkedin.com" and not hostname.endswith(".linkedin.com"):
        raise ValueError(f"{field_name} must be a linkedin.com URL.")

    return cleaned


def normalize_and_validate_phone(value: str | None) -> str | None:
    """Trim and validate a phone number string."""
    cleaned = normalize_optional_text(
        value,
        field_name="Phone",
        max_length=MAX_PHONE_LENGTH,
    )
    if cleaned is None:
        return None
    if not _PHONE_ALLOWED_REGEX.fullmatch(cleaned):
        raise ValueError("Invalid phone number format.")
    digit_count = sum(ch.isdigit() for ch in cleaned)
    if digit_count < 3:
        raise ValueError("Phone number must contain at least 3 digits.")
    return cleaned


def escape_like_pattern(term: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_currency_code(value: str) -> str:
    """Normalize and validate an ISO-4217 3-letter currency code."""
    cleaned = value.strip().upper()
    if not _CURRENCY_CODE_REGEX.fullmatch(cleaned):
        raise ValueError("Currency must be a 3-letter uppercase ISO code (for example, USD).")
    return cleaned


def ensure_utc_datetime(value: datetime | None, *, field_name: str) -> datetime | None:
    """Validate timezone awareness and normalize a datetime to UTC."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone offset.")
    return value.astimezone(timezone.utc)
