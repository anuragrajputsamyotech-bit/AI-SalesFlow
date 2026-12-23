export function extractApiErrorMessage(error, fallback = 'An unexpected error occurred.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const firstMsg = detail[0]?.msg;
    if (typeof firstMsg === 'string' && firstMsg.trim()) {
      return firstMsg;
    }
  }
  if (error?.code === 'ECONNABORTED') {
    return 'Request timed out. Please check your connection and try again.';
  }
  if (!error?.response && error?.request) {
    return 'Unable to reach the server. Please verify the backend service is running.';
  }
  return fallback;
}
