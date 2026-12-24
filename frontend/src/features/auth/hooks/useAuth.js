import { useCallback } from 'react';
import { useDispatch, useSelector } from 'react-redux';

import { getPermissionScope, hasUiPermission } from '../../../utils/permissions';
import {
  clearAuthError,
  loginUser,
  logoutUser,
  selectAuthError,
  selectAuthInitialized,
  selectAuthStatus,
  selectCurrentUser,
  selectIsAuthenticated,
  selectSessionMessage,
} from '../slices/authSlice';

export function useAuth() {
  const dispatch = useDispatch();
  const user = useSelector(selectCurrentUser);
  const isAuthenticated = useSelector(selectIsAuthenticated);
  const status = useSelector(selectAuthStatus);
  const initialized = useSelector(selectAuthInitialized);
  const error = useSelector(selectAuthError);
  const sessionMessage = useSelector(selectSessionMessage);

  const login = useCallback(
    (credentials) => dispatch(loginUser(credentials)).unwrap(),
    [dispatch]
  );

  const logout = useCallback(() => dispatch(logoutUser()), [dispatch]);

  const clearError = useCallback(() => dispatch(clearAuthError()), [dispatch]);

  const can = useCallback(
    (permission, minimumScope = null) => hasUiPermission(user, permission, minimumScope),
    [user]
  );

  const scopeOf = useCallback(
    (permission) => getPermissionScope(user, permission),
    [user]
  );

  return {
    user,
    isAuthenticated,
    status,
    initialized,
    error,
    sessionMessage,
    isLoading: status === 'authenticating',
    login,
    logout,
    clearError,
    can,
    scopeOf,
  };
}
