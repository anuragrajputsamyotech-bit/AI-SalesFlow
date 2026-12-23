export const PERMISSIONS = {
  USERS_READ: 'users:read',
  LEADS_READ: 'leads:read',
  COMPANIES_READ: 'companies:read',
  CONTACTS_READ: 'contacts:read',
  LEAD_ACTIVITIES_READ: 'lead_activities:read',
};

const BASELINE_ROLE_NAV_PERMISSIONS = {
  admin: [
    PERMISSIONS.USERS_READ,
    PERMISSIONS.LEADS_READ,
    PERMISSIONS.COMPANIES_READ,
    PERMISSIONS.CONTACTS_READ,
    PERMISSIONS.LEAD_ACTIVITIES_READ,
  ],
  sales_manager: [
    PERMISSIONS.LEADS_READ,
    PERMISSIONS.COMPANIES_READ,
    PERMISSIONS.CONTACTS_READ,
    PERMISSIONS.LEAD_ACTIVITIES_READ,
  ],
  sales_executive: [
    PERMISSIONS.LEADS_READ,
    PERMISSIONS.COMPANIES_READ,
    PERMISSIONS.CONTACTS_READ,
    PERMISSIONS.LEAD_ACTIVITIES_READ,
  ],
};

/**
 * Resolve effective UI navigation permissions from backend-provided user data.
 * Uses explicit `user.permissions` when available (future Option B RBAC),
 * falling back to baseline role UI hints while keeping backend auth authoritative.
 */
export function getUserPermissionSet(user) {
  if (!user) {
    return new Set();
  }

  if (Array.isArray(user.permissions)) {
    return new Set(user.permissions);
  }

  if (user.permissions && typeof user.permissions === 'object') {
    return new Set(Object.keys(user.permissions));
  }

  return new Set(BASELINE_ROLE_NAV_PERMISSIONS[user.role] || []);
}

export function hasUiPermission(user, requiredPermission) {
  if (!requiredPermission) {
    return Boolean(user);
  }
  return getUserPermissionSet(user).has(requiredPermission);
}

export function formatRoleLabel(role) {
  if (!role) {
    return 'Team Member';
  }
  return role
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}
