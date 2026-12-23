import { httpClient, publicHttpClient } from '../../../services/api/httpClient';

export async function loginRequest({ email, password }) {
  const response = await publicHttpClient.post('/auth/login', { email, password });
  return response.data;
}

export async function refreshRequest(refreshToken) {
  const response = await publicHttpClient.post('/auth/refresh', {
    refresh_token: refreshToken,
  });
  return response.data;
}

export async function logoutRequest() {
  await httpClient.post('/auth/logout');
}

export async function fetchCurrentUserRequest() {
  const response = await httpClient.get('/auth/me');
  return response.data;
}
