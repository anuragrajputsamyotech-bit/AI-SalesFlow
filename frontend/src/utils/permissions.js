export const ACCESS_SCOPES = {
  OWN: 'own',
  TEAM: 'team',
  ALL: 'all',
};

const SCOPE_RANK = {
  [ACCESS_SCOPES.OWN]: 1,
  [ACCESS_SCOPES.TEAM]: 2,
  [ACCESS_SCOPES.ALL]: 3,
};

export const PERMISSIONS = {
  USERS_READ: 'users:read',
  USERS_CREATE: 'users:create',
  USERS_UPDATE: 'users:update',
  USERS_MANAGE_STATUS: 'users:manage_status',

  COMPANIES_READ: 'companies:read',
  COMPANIES_CREATE: 'companies:create',
  COMPANIES_UPDATE: 'companies:update',
  COMPANIES_ARCHIVE: 'companies:archive',

  CONTACTS_READ: 'contacts:read',
  CONTACTS_CREATE: 'contacts:create',
  CONTACTS_UPDATE: 'contacts:update',
  CONTACTS_ARCHIVE: 'contacts:archive',

  LEADS_READ: 'leads:read',
  LEADS_CREATE: 'leads:create',
  LEADS_UPDATE: 'leads:update',
  LEADS_ASSIGN: 'leads:assign',
  LEADS_TRANSITION_STATUS: 'leads:transition_status',
  LEADS_ARCHIVE: 'leads:archive',

  LEAD_ACTIVITIES_READ: 'lead_activities:read',
  LEAD_ACTIVITIES_CREATE: 'lead_activities:create',
};

const BASELINE_ROLE_PERMISSION_SCOPES = {
  admin: Object.fromEntries(
    Object.values(PERMISSIONS).map((perm) => [perm, ACCESS_SCOPES.ALL])
  ),
  sales_manager: {
    [PERMISSIONS.COMPANIES_READ]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.COMPANIES_CREATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.COMPANIES_UPDATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.COMPANIES_ARCHIVE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.CONTACTS_READ]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.CONTACTS_CREATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.CONTACTS_UPDATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.CONTACTS_ARCHIVE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_READ]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_CREATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_UPDATE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_ASSIGN]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_TRANSITION_STATUS]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEADS_ARCHIVE]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEAD_ACTIVITIES_READ]: ACCESS_SCOPES.ALL,
    [PERMISSIONS.LEAD_ACTIVITIES_CREATE]: ACCESS_SCOPES.ALL,
  },
  sales_executive: {
    [PERMISSIONS.COMPANIES_READ]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.COMPANIES_CREATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.COMPANIES_UPDATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.CONTACTS_READ]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.CONTACTS_CREATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.CONTACTS_UPDATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEADS_READ]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEADS_CREATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEADS_UPDATE]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEADS_TRANSITION_STATUS]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEAD_ACTIVITIES_READ]: ACCESS_SCOPES.OWN,
    [PERMISSIONS.LEAD_ACTIVITIES_CREATE]: ACCESS_SCOPES.OWN,
  },
};

/**
 * Resolve permission -> scope map for an authenticated user.
 * Prefers explicit backend-supplied `user.permissions` (future dynamic RBAC)
 * and falls back to baseline role scopes while backend auth stays authoritative.
 */
export function getUserPermissionMap(user) {
  const map = new Map();
  if (!user) {
    return map;
  }

  if (Array.isArray(user.permissions)) {
    for (const perm of user.permissions) {
      if (typeof perm === 'string') {
        map.set(perm, ACCESS_SCOPES.OWN);
      } else if (perm && typeof perm === 'object' && perm.permission) {
        map.set(perm.permission, perm.scope || ACCESS_SCOPES.OWN);
      }
    }
    return map;
  }

  if (user.permissions && typeof user.permissions === 'object') {
    for (const [perm, scope] of Object.entries(user.permissions)) {
      if (scope) {
        map.set(perm, scope);
      }
    }
    return map;
  }

  const baseline = BASELINE_ROLE_PERMISSION_SCOPES[user.role] || {};
  for (const [perm, scope] of Object.entries(baseline)) {
    map.set(perm, scope);
  }
  return map;
}

export function getUserPermissionSet(user) {
  return new Set(getUserPermissionMap(user).keys());
}

export function getPermissionScope(user, permission) {
  if (!user || !permission) {
    return null;
  }
  return getUserPermissionMap(user).get(permission) || null;
}

export function hasUiPermission(user, requiredPermission, minimumScope = null) {
  if (!requiredPermission) {
    return Boolean(user);
  }
  const grantedScope = getPermissionScope(user, requiredPermission);
  if (!grantedScope) {
    return false;
  }
  if (!minimumScope) {
    return true;
  }
  return (SCOPE_RANK[grantedScope] || 0) >= (SCOPE_RANK[minimumScope] || 0);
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

export function formatScopeLabel(scope) {
  if (!scope) {
    return null;
  }
  if (scope === ACCESS_SCOPES.ALL) {
    return 'All Records';
  }
  if (scope === ACCESS_SCOPES.TEAM) {
    return 'Team Records';
  }
  return 'Own Records';
}
