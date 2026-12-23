import { MemoryRouter } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '../../app/App';
import AppRouter from '../../app/router';
import { createAppStore } from '../../app/store';
import { httpClient } from '../../services/api/httpClient';
import {
  ejectAuthInterceptors,
  setupAuthInterceptors,
} from '../../services/interceptors/authInterceptor';
import * as authApi from './api/authApi';

vi.mock('./api/authApi', () => ({
  loginRequest: vi.fn(),
  refreshRequest: vi.fn(),
  logoutRequest: vi.fn(),
  fetchCurrentUserRequest: vi.fn(),
}));

function renderAuthenticatedApp({ initialEntries = ['/dashboard'], user }) {
  const testStore = createAppStore({
    auth: {
      user,
      accessToken: 'valid-access-token',
      refreshToken: 'valid-refresh-token',
      expiresAt: Date.now() + 900_000,
      status: 'authenticated',
      initialized: true,
      error: null,
      sessionMessage: null,
    },
  });

  const testQueryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  render(
    <AppProviders
      appStore={testStore}
      appQueryClient={testQueryClient}
      enableSessionBootstrap={false}
    >
      <MemoryRouter initialEntries={initialEntries}>
        <AppRouter />
      </MemoryRouter>
    </AppProviders>
  );

  return { testStore };
}

describe('Authentication and RBAC Workspace Flow', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ejectAuthInterceptors();
  });

  it('redirects unauthenticated visitors from protected routes to /login', async () => {
    const testStore = createAppStore({
      auth: {
        user: null,
        accessToken: null,
        refreshToken: null,
        expiresAt: null,
        status: 'unauthenticated',
        initialized: true,
        error: null,
        sessionMessage: null,
      },
    });

    render(
      <AppProviders appStore={testStore} enableSessionBootstrap={false}>
        <MemoryRouter initialEntries={['/dashboard']}>
          <AppRouter />
        </MemoryRouter>
      </AppProviders>
    );

    expect(
      await screen.findByRole('heading', { name: /sign in to your account/i })
    ).toBeInTheDocument();
  });

  it('hides admin-only User Management navigation for sales_executive and blocks direct route access', async () => {
    renderAuthenticatedApp({
      initialEntries: ['/users'],
      user: {
        id: '22222222-2222-2222-2222-222222222222',
        full_name: 'Sales Executive',
        email: 'exec@aisalesflow.local',
        role: 'sales_executive',
      },
    });

    expect(await screen.findByText(/access restricted/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /user management/i })).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /leads/i }).length).toBeGreaterThan(0);
  });

  it('logs out via /auth/logout, clears Redux auth state, and redirects to /login', async () => {
    const user = userEvent.setup();
    authApi.logoutRequest.mockResolvedValue(undefined);

    const { testStore } = renderAuthenticatedApp({
      initialEntries: ['/dashboard'],
      user: {
        id: '11111111-1111-1111-1111-111111111111',
        full_name: 'Admin User',
        email: 'admin@aisalesflow.local',
        role: 'admin',
      },
    });

    expect(await screen.findByRole('link', { name: /user management/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /user profile menu/i }));
    expect(await screen.findByText('admin@aisalesflow.local')).toBeInTheDocument();
    expect(screen.getByText(/profile information/i)).toBeInTheDocument();

    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));

    await waitFor(() => {
      expect(authApi.logoutRequest).toHaveBeenCalledTimes(1);
      expect(testStore.getState().auth.status).toBe('unauthenticated');
      expect(testStore.getState().auth.accessToken).toBeNull();
    });

    expect(
      await screen.findByRole('heading', { name: /sign in to your account/i })
    ).toBeInTheDocument();
  });

  it('deduplicates concurrent 401 refresh calls using a single-flight refresh lock', async () => {
    const testStore = createAppStore({
      auth: {
        user: {
          id: '11111111-1111-1111-1111-111111111111',
          full_name: 'Admin User',
          email: 'admin@aisalesflow.local',
          role: 'admin',
        },
        accessToken: 'expired-access',
        refreshToken: 'refresh-old',
        expiresAt: Date.now() + 900_000,
        status: 'authenticated',
        initialized: true,
        error: null,
        sessionMessage: null,
      },
    });

    authApi.refreshRequest.mockResolvedValue({
      access_token: 'fresh-access',
      refresh_token: 'refresh-new',
      token_type: 'bearer',
      expires_in: 900,
    });

    let attemptCount = 0;
    const originalAdapter = httpClient.defaults.adapter;
    httpClient.defaults.adapter = async (config) => {
      attemptCount += 1;
      if (config.headers?.Authorization === 'Bearer expired-access') {
        const err = new Error('Unauthorized');
        err.config = config;
        err.response = {
          status: 401,
          data: { detail: 'Invalid or expired token.' },
          headers: {},
          config,
        };
        throw err;
      }

      return {
        data: { ok: true, attempt: attemptCount },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    const eject = setupAuthInterceptors(testStore);
    try {
      const [res1, res2] = await Promise.all([
        httpClient.get('/leads'),
        httpClient.get('/companies'),
      ]);

      expect(res1.status).toBe(200);
      expect(res2.status).toBe(200);
      expect(authApi.refreshRequest).toHaveBeenCalledTimes(1);
      expect(authApi.refreshRequest).toHaveBeenCalledWith('refresh-old');
      expect(testStore.getState().auth.accessToken).toBe('fresh-access');
      expect(testStore.getState().auth.refreshToken).toBe('refresh-new');
    } finally {
      eject();
      httpClient.defaults.adapter = originalAdapter;
    }
  });

  it('clears session state when refresh token rotation fails on 401', async () => {
    const testStore = createAppStore({
      auth: {
        user: {
          id: '11111111-1111-1111-1111-111111111111',
          full_name: 'Admin User',
          email: 'admin@aisalesflow.local',
          role: 'admin',
        },
        accessToken: 'expired-access',
        refreshToken: 'revoked-refresh',
        expiresAt: Date.now() + 900_000,
        status: 'authenticated',
        initialized: true,
        error: null,
        sessionMessage: null,
      },
    });

    authApi.refreshRequest.mockRejectedValue({
      response: { status: 401, data: { detail: 'Invalid or expired refresh token.' } },
    });

    const originalAdapter = httpClient.defaults.adapter;
    httpClient.defaults.adapter = async (config) => {
      const err = new Error('Unauthorized');
      err.config = config;
      err.response = {
        status: 401,
        data: { detail: 'Unauthorized' },
        headers: {},
        config,
      };
      throw err;
    };

    const eject = setupAuthInterceptors(testStore);
    try {
      await expect(httpClient.get('/leads')).rejects.toBeTruthy();
      expect(testStore.getState().auth.status).toBe('unauthenticated');
      expect(testStore.getState().auth.accessToken).toBeNull();
      expect(testStore.getState().auth.refreshToken).toBeNull();
      expect(testStore.getState().auth.sessionMessage).toMatch(/expired or was revoked/i);
    } finally {
      eject();
      httpClient.defaults.adapter = originalAdapter;
    }
  });
});
