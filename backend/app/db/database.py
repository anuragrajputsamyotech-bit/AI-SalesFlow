from collections.abc import Generator
from urllib.parse import quote

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    echo=settings.DEBUG,
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a scoped SQLAlchemy session and ensure it is always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _sanitize_db_error(message: str) -> str:
    """Redact credentials and the full database URL from error messages."""
    sanitized = message.replace(settings.DATABASE_URL, "<DATABASE_URL>")
    password = engine.url.password
    if password:
        sanitized = sanitized.replace(password, "***")
        sanitized = sanitized.replace(quote(password, safe=""), "***")
    return sanitized


def check_database_connection() -> dict[str, str]:
    """Verify PostgreSQL connectivity by executing SELECT 1."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar_one()
        if result != 1:
            raise RuntimeError("Unexpected response from database connectivity check.")
        return {"status": "connected"}
    except SQLAlchemyError as exc:
        detail = str(exc.orig) if getattr(exc, "orig", None) is not None else str(exc)
        raise RuntimeError(
            f"Database connection failed ({type(exc).__name__}): {_sanitize_db_error(detail)}"
        ) from None
