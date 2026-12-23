import { MemoryRouter } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '../../../app/App';
import AppRouter from '../../../app/router';
import { createAppStore } from '../../../app/store';
import * as authApi from '../api/authApi';

vi.mock('../api/authApi', () => ({
  loginRequest: vi.fn(),
  refreshRequest: vi.fn(),
  logoutRequest: vi.fn(),
  fetchCurrentUserRequest: vi.fn(),
}));

function renderWithRouter(initialEntries = ['/login'], preloadedState) {
  const testStore = createAppStore(preloadedState);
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

  return { testStore, testQueryClient };
}

describe('LoginPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows validation errors for invalid email and blank password', async () => {
    const user = userEvent.setup();
    renderWithRouter(['/login'], {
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

    await user.type(screen.getByLabelText(/work email/i), 'not-an-email');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByText('Enter a valid work email address.')).toBeInTheDocument();
    expect(await screen.findByText('Password is required.')).toBeInTheDocument();
    expect(authApi.loginRequest).not.toHaveBeenCalled();
  });

  it('toggles password visibility when clicking the adornment button', async () => {
    const user = userEvent.setup();
    renderWithRouter(['/login'], {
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

    const passwordInput = screen.getByLabelText(/^password$/i);
    expect(passwordInput).toHaveAttribute('type', 'password');

    await user.click(screen.getByRole('button', { name: /show password/i }));
    expect(passwordInput).toHaveAttribute('type', 'text');

    await user.click(screen.getByRole('button', { name: /hide password/i }));
    expect(passwordInput).toHaveAttribute('type', 'password');
  });

  it('shows loading state and navigates to dashboard on successful login', async () => {
    let resolveLogin;
    authApi.loginRequest.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveLogin = resolve;
        })
    );

    const { testStore } = renderWithRouter(['/login'], {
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

    fireEvent.change(screen.getByLabelText(/work email/i), {
      target: { value: 'admin@aisalesflow.local' },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: 'StrongPass123!' },
    });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByText(/signing in\.\.\./i)).toBeInTheDocument();

    resolveLogin({
      access_token: 'access-123',
      refresh_token: 'refresh-123',
      token_type: 'bearer',
      expires_in: 900,
      user: {
        id: '11111111-1111-1111-1111-111111111111',
        full_name: 'Admin User',
        email: 'admin@aisalesflow.local',
        role: 'admin',
      },
    });

    await waitFor(() => {
      expect(screen.getByText(/sales workspace overview/i)).toBeInTheDocument();
    });

    expect(testStore.getState().auth.accessToken).toBe('access-123');
    expect(testStore.getState().auth.refreshToken).toBe('refresh-123');
    expect(window.localStorage.length).toBe(0);
  });

  it('displays backend authentication errors returned by login endpoint', async () => {
    authApi.loginRequest.mockRejectedValue({
      response: {
        status: 401,
        data: { detail: 'Invalid email or password.' },
      },
    });

    renderWithRouter(['/login'], {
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

    fireEvent.change(screen.getByLabelText(/work email/i), {
      target: { value: 'wrong@aisalesflow.local' },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: 'bad-password' },
    });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Invalid email or password.');
  });
});
