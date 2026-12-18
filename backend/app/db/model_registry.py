"""Central registry of SQLAlchemy models for Alembic metadata discovery."""

from app.modules.auth.models import UserSession  # noqa: F401
from app.modules.companies.models import Company  # noqa: F401
from app.modules.contacts.models import Contact  # noqa: F401
from app.modules.leads.models import Lead, LeadActivity  # noqa: F401
from app.modules.users.models import User  # noqa: F401

__all__ = [
    "Company",
    "Contact",
    "Lead",
    "LeadActivity",
    "User",
    "UserSession",
]
