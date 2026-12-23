import { configureStore } from '@reduxjs/toolkit';

import authReducer from '../features/auth/slices/authSlice';

export function createAppStore(preloadedState) {
  return configureStore({
    reducer: {
      auth: authReducer,
    },
    preloadedState,
  });
}

export const store = createAppStore();
