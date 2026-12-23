import { useEffect } from 'react';
import { Provider } from 'react-redux';
import { BrowserRouter } from 'react-router-dom';
import CssBaseline from '@mui/material/CssBaseline';
import { ThemeProvider } from '@mui/material/styles';
import { QueryClientProvider } from '@tanstack/react-query';

import { restoreSession } from '../features/auth/slices/authSlice';
import { setupAuthInterceptors } from '../services/interceptors/authInterceptor';
import theme from '../theme';
import { queryClient } from './queryClient';
import AppRouter from './router';
import { store as defaultStore } from './store';

export function AppProviders({
  children,
  appStore = defaultStore,
  appQueryClient = queryClient,
  enableSessionBootstrap = true,
}) {
  useEffect(() => {
    const eject = setupAuthInterceptors(appStore);
    if (enableSessionBootstrap) {
      appStore.dispatch(restoreSession());
    }
    return () => {
      eject();
    };
  }, [appStore, enableSessionBootstrap]);

  return (
    <Provider store={appStore}>
      <QueryClientProvider client={appQueryClient}>
        <ThemeProvider theme={theme}>
          <CssBaseline />
          {children}
        </ThemeProvider>
      </QueryClientProvider>
    </Provider>
  );
}

export default function App() {
  return (
    <AppProviders>
      <BrowserRouter>
        <AppRouter />
      </BrowserRouter>
    </AppProviders>
  );
}
