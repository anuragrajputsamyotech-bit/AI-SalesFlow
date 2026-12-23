import { createAsyncThunk, createSlice } from '@reduxjs/toolkit';

import { queryClient } from '../../../app/queryClient';
import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import {
  fetchCurrentUserRequest,
  loginRequest,
  logoutRequest,
} from '../api/authApi';

const initialState = {
  user: null,
  accessToken: null,
  refreshToken: null,
  expiresAt: null,
  status: 'idle',
  initialized: false,
  error: null,
  sessionMessage: null,
};

export const loginUser = createAsyncThunk(
  'auth/loginUser',
  async ({ email, password }, { rejectWithValue }) => {
    try {
      const data = await loginRequest({ email, password });
      return {
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
        expiresIn: data.expires_in,
        user: data.user,
      };
    } catch (error) {
      return rejectWithValue(
        extractApiErrorMessage(error, 'Invalid email or password.')
      );
    }
  }
);

export const restoreSession = createAsyncThunk(
  'auth/restoreSession',
  async (_, { getState, rejectWithValue }) => {
    const { accessToken, refreshToken } = getState().auth;
    if (!accessToken && !refreshToken) {
      return null;
    }

    try {
      const user = await fetchCurrentUserRequest();
      return user;
    } catch (error) {
      return rejectWithValue(
        extractApiErrorMessage(error, 'Session could not be verified.')
      );
    }
  }
);

export const logoutUser = createAsyncThunk(
  'auth/logoutUser',
  async (_, { getState }) => {
    const { accessToken } = getState().auth;
    try {
      if (accessToken) {
        await logoutRequest();
      }
    } catch {
      // Clear local session state even if the backend session was already revoked or expired.
    } finally {
      queryClient.clear();
    }
  }
);

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    tokensRotated(state, action) {
      const { access_token: accessToken, refresh_token: refreshToken, expires_in: expiresIn } =
        action.payload;
      state.accessToken = accessToken;
      state.refreshToken = refreshToken;
      state.expiresAt = Date.now() + Number(expiresIn || 900) * 1000;
      state.status = 'authenticated';
      state.error = null;
      state.sessionMessage = null;
    },
    clearAuthState(state, action) {
      state.user = null;
      state.accessToken = null;
      state.refreshToken = null;
      state.expiresAt = null;
      state.status = 'unauthenticated';
      state.initialized = true;
      state.error = null;
      state.sessionMessage = action.payload?.reason || null;
    },
    clearAuthError(state) {
      state.error = null;
      state.sessionMessage = null;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(loginUser.pending, (state) => {
        state.status = 'authenticating';
        state.error = null;
        state.sessionMessage = null;
      })
      .addCase(loginUser.fulfilled, (state, action) => {
        const { accessToken, refreshToken, expiresIn, user } = action.payload;
        state.user = user;
        state.accessToken = accessToken;
        state.refreshToken = refreshToken;
        state.expiresAt = Date.now() + Number(expiresIn || 900) * 1000;
        state.status = 'authenticated';
        state.initialized = true;
        state.error = null;
        state.sessionMessage = null;
      })
      .addCase(loginUser.rejected, (state, action) => {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        state.expiresAt = null;
        state.status = 'unauthenticated';
        state.initialized = true;
        state.error = action.payload || 'Invalid email or password.';
      })
      .addCase(restoreSession.pending, (state) => {
        state.status = 'authenticating';
      })
      .addCase(restoreSession.fulfilled, (state, action) => {
        state.initialized = true;
        if (action.payload) {
          state.user = action.payload;
          state.status = 'authenticated';
        } else {
          state.user = null;
          state.status = 'unauthenticated';
        }
      })
      .addCase(restoreSession.rejected, (state) => {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        state.expiresAt = null;
        state.status = 'unauthenticated';
        state.initialized = true;
      })
      .addCase(logoutUser.fulfilled, (state) => {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        state.expiresAt = null;
        state.status = 'unauthenticated';
        state.initialized = true;
        state.error = null;
        state.sessionMessage = null;
      });
  },
});

export const { tokensRotated, clearAuthState, clearAuthError } = authSlice.actions;

export const selectCurrentUser = (state) => state.auth.user;
export const selectIsAuthenticated = (state) =>
  Boolean(state.auth.accessToken && state.auth.user);
export const selectAuthStatus = (state) => state.auth.status;
export const selectAuthInitialized = (state) => state.auth.initialized;
export const selectAuthError = (state) => state.auth.error;
export const selectSessionMessage = (state) => state.auth.sessionMessage;

export default authSlice.reducer;
