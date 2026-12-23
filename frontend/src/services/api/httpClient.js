import axios from 'axios';

import { APP_CONFIG } from '../../utils/env';

const sharedConfig = {
  baseURL: APP_CONFIG.apiBaseUrl,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
};

export const publicHttpClient = axios.create(sharedConfig);
export const httpClient = axios.create(sharedConfig);
