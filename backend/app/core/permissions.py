from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

from app.modules.users.models import User, UserRole

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class AccessScope(StrEnum):
    """Record-level access scope for CRM permissions (team reserved for future)."""

    OWN = "own"
    TEAM = "team"
    ALL = "all"


_SCOPE_RANK: dict[AccessScope, int] = {
    AccessScope.OWN: 1,
    AccessScope.TEAM: 2,
    AccessScope.ALL: 3,
}


class Permission(StrEnum):
    """Canonical granular permissions across CRM and administration modules."""

    USERS_READ = "users:read"
    USERS_CREATE = "users:create"
    USERS_UPDATE = "users:update"
    USERS_MANAGE_STATUS = "users:manage_status"

    COMPANIES_READ = "companies:read"
    COMPANIES_CREATE = "companies:create"
    COMPANIES_UPDATE = "companies:update"
    COMPANIES_ARCHIVE = "companies:archive"

    CONTACTS_READ = "contacts:read"
    CONTACTS_CREATE = "contacts:create"
    CONTACTS_UPDATE = "contacts:update"
    CONTACTS_ARCHIVE = "contacts:archive"

    LEADS_READ = "leads:read"
    LEADS_CREATE = "leads:create"
    LEADS_UPDATE = "leads:update"
    LEADS_ASSIGN = "leads:assign"
    LEADS_TRANSITION_STATUS = "leads:transition_status"
    LEADS_ARCHIVE = "leads:archive"

    LEAD_ACTIVITIES_READ = "lead_activities:read"
    LEAD_ACTIVITIES_CREATE = "lead_activities:create"


_ALL_PERMISSIONS_MAP: Mapping[Permission, AccessScope] = MappingProxyType(
    {permission: AccessScope.ALL for permission in Permission}
)

_SALES_MANAGER_PERMISSIONS_MAP: Mapping[Permission, AccessScope] = MappingProxyType(
    {
        Permission.COMPANIES_READ: AccessScope.ALL,
        Permission.COMPANIES_CREATE: AccessScope.ALL,
        Permission.COMPANIES_UPDATE: AccessScope.ALL,
        Permission.COMPANIES_ARCHIVE: AccessScope.ALL,
        Permission.CONTACTS_READ: AccessScope.ALL,
        Permission.CONTACTS_CREATE: AccessScope.ALL,
        Permission.CONTACTS_UPDATE: AccessScope.ALL,
        Permission.CONTACTS_ARCHIVE: AccessScope.ALL,
        Permission.LEADS_READ: AccessScope.ALL,
        Permission.LEADS_CREATE: AccessScope.ALL,
        Permission.LEADS_UPDATE: AccessScope.ALL,
        Permission.LEADS_ASSIGN: AccessScope.ALL,
        Permission.LEADS_TRANSITION_STATUS: AccessScope.ALL,
        Permission.LEADS_ARCHIVE: AccessScope.ALL,
        Permission.LEAD_ACTIVITIES_READ: AccessScope.ALL,
        Permission.LEAD_ACTIVITIES_CREATE: AccessScope.ALL,
    }
)

_SALES_EXECUTIVE_PERMISSIONS_MAP: Mapping[Permission, AccessScope] = MappingProxyType(
    {
        Permission.COMPANIES_READ: AccessScope.OWN,
        Permission.COMPANIES_CREATE: AccessScope.OWN,
        Permission.COMPANIES_UPDATE: AccessScope.OWN,
        Permission.CONTACTS_READ: AccessScope.OWN,
        Permission.CONTACTS_CREATE: AccessScope.OWN,
        Permission.CONTACTS_UPDATE: AccessScope.OWN,
        Permission.LEADS_READ: AccessScope.OWN,
        Permission.LEADS_CREATE: AccessScope.OWN,
        Permission.LEADS_UPDATE: AccessScope.OWN,
        Permission.LEADS_TRANSITION_STATUS: AccessScope.OWN,
        Permission.LEAD_ACTIVITIES_READ: AccessScope.OWN,
        Permission.LEAD_ACTIVITIES_CREATE: AccessScope.OWN,
    }
)

_BASELINE_ROLE_PERMISSIONS: dict[UserRole, Mapping[Permission, AccessScope]] = {
    UserRole.ADMIN: _ALL_PERMISSIONS_MAP,
    UserRole.SALES_MANAGER: _SALES_MANAGER_PERMISSIONS_MAP,
    UserRole.SALES_EXECUTIVE: _SALES_EXECUTIVE_PERMISSIONS_MAP,
}


@dataclass(frozen=True, slots=True)
class AccessContext:
    """Resolved authenticated user permissions and record-access scopes."""

    user: User
    permissions: Mapping[Permission, AccessScope]

    def __post_init__(self) -> None:
        normalized = MappingProxyType(
            {
                Permission(perm): AccessScope(scope)
                for perm, scope in self.permissions.items()
            }
        )
        object.__setattr__(self, "permissions", normalized)

    @property
    def permission_codes(self) -> frozenset[Permission]:
        return frozenset(self.permissions.keys())

    def get_scope(self, permission: Permission) -> AccessScope | None:
        return self.permissions.get(permission)

    def has_permission(
        self,
        permission: Permission,
        minimum_scope: AccessScope | None = None,
    ) -> bool:
        granted_scope = self.permissions.get(permission)
        if granted_scope is None:
            return False
        if minimum_scope is None:
            return True
        return _SCOPE_RANK[granted_scope] >= _SCOPE_RANK[minimum_scope]


def resolve_role_permissions(role: UserRole) -> Mapping[Permission, AccessScope]:
    """Return baseline permission-to-scope mapping for a predefined UserRole."""
    resolved_role = UserRole(role)
    return _BASELINE_ROLE_PERMISSIONS[resolved_role]


def resolve_access_context(
    user: User,
    db: "Session | None" = None,
) -> AccessContext:
    """Resolve effective permissions and scopes for an authenticated user.

    Accepts an optional SQLAlchemy Session so future dynamic role-permission
    resolution (Option B) can query custom roles without altering callers.
    """
    _ = db
    role_permissions = resolve_role_permissions(user.role)
    return AccessContext(user=user, permissions=role_permissions)
