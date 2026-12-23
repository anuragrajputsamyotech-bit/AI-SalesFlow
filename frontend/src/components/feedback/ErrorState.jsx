import { Alert, AlertTitle, Button } from '@mui/material';

export default function ErrorState({
  title = 'Unable to load data',
  message = 'An unexpected error occurred. Please try again.',
  onRetry,
}) {
  return (
    <Alert
      severity="error"
      action={
        onRetry ? (
          <Button color="error" size="small" variant="outlined" onClick={onRetry}>
            Retry
          </Button>
        ) : null
      }
    >
      <AlertTitle>{title}</AlertTitle>
      {message}
    </Alert>
  );
}
