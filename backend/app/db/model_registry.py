"""Central registry of SQLAlchemy models for Alembic metadata discovery."""

from app.modules.auth.models import UserSession  # noqa: F401
from app.modules.users.models import User  # noqa: F401

__all__ = ["User", "UserSession"]
