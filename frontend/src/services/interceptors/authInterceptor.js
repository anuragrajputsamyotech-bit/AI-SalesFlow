import { queryClient } from '../../app/queryClient';
import { refreshRequest } from '../../features/auth/api/authApi';
import {
  clearAuthState,
  tokensRotated,
} from '../../features/auth/slices/authSlice';
import { httpClient } from '../api/httpClient';

const PROACTIVE_REFRESH_BUFFER_MS = 30_000;

let refreshInFlightPromise = null;
let requestInterceptorId = null;
let responseInterceptorId = null;

export async function executeSingleFlightRefresh(store) {
  if (refreshInFlightPromise) {
    return refreshInFlightPromise;
  }

  const { refreshToken } = store.getState().auth;
  if (!refreshToken) {
    store.dispatch(
      clearAuthState({ reason: 'Your session has expired. Please sign in again.' })
    );
    queryClient.clear();
    return null;
  }

  refreshInFlightPromise = (async () => {
    try {
      const tokenData = await refreshRequest(refreshToken);
      store.dispatch(tokensRotated(tokenData));
      return tokenData.access_token;
    } catch (error) {
      store.dispatch(
        clearAuthState({
          reason: 'Your session expired or was revoked. Please sign in again.',
        })
      );
      queryClient.clear();
      throw error;
    } finally {
      refreshInFlightPromise = null;
    }
  })();

  return refreshInFlightPromise;
}

export function ejectAuthInterceptors() {
  if (requestInterceptorId !== null) {
    httpClient.interceptors.request.eject(requestInterceptorId);
    requestInterceptorId = null;
  }
  if (responseInterceptorId !== null) {
    httpClient.interceptors.response.eject(responseInterceptorId);
    responseInterceptorId = null;
  }
  refreshInFlightPromise = null;
}

export function setupAuthInterceptors(store) {
  ejectAuthInterceptors();

  requestInterceptorId = httpClient.interceptors.request.use(async (config) => {
    const authState = store.getState().auth;
    const isLogoutRequest = Boolean(config.url && config.url.includes('/auth/logout'));

    if (
      !isLogoutRequest &&
      authState.accessToken &&
      authState.refreshToken &&
      authState.expiresAt &&
      Date.now() >= authState.expiresAt - PROACTIVE_REFRESH_BUFFER_MS
    ) {
      try {
        await executeSingleFlightRefresh(store);
      } catch {
        // Error handling and state cleanup are executed inside executeSingleFlightRefresh.
      }
    }

    const latestToken = store.getState().auth.accessToken;
    if (latestToken) {
      config.headers = config.headers || {};
      config.headers.Authorization = `Bearer ${latestToken}`;
    }
    return config;
  });

  responseInterceptorId = httpClient.interceptors.response.use(
    (response) => response,
    async (error) => {
      const originalRequest = error?.config;
      const statusCode = error?.response?.status;

      if (statusCode !== 401 || !originalRequest) {
        return Promise.reject(error);
      }

      const url = originalRequest.url || '';
      if (
        originalRequest._retry ||
        url.includes('/auth/login') ||
        url.includes('/auth/refresh') ||
        url.includes('/auth/logout')
      ) {
        if (!url.includes('/auth/login')) {
          store.dispatch(
            clearAuthState({
              reason: 'Your session expired or was revoked. Please sign in again.',
            })
          );
          queryClient.clear();
        }
        return Promise.reject(error);
      }

      if (!store.getState().auth.refreshToken) {
        store.dispatch(
          clearAuthState({
            reason: 'Your session has expired. Please sign in again.',
          })
        );
        queryClient.clear();
        return Promise.reject(error);
      }

      originalRequest._retry = true;
      try {
        const nextAccessToken = await executeSingleFlightRefresh(store);
        if (!nextAccessToken) {
          return Promise.reject(error);
        }
        originalRequest.headers = originalRequest.headers || {};
        originalRequest.headers.Authorization = `Bearer ${nextAccessToken}`;
        return httpClient(originalRequest);
      } catch (refreshError) {
        return Promise.reject(refreshError);
      }
    }
  );

  return ejectAuthInterceptors;
}
