import { Box, CircularProgress, Stack, Typography } from '@mui/material';

export default function LoadingState({ message = 'Loading...', fullScreen = false }) {
  return (
    <Box
      role="status"
      aria-live="polite"
      sx={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: fullScreen ? '100vh' : 220,
        p: 3,
      }}
    >
      <Stack alignItems="center" spacing={1.5}>
        <CircularProgress size={32} color="primary" />
        <Typography variant="body2" color="text.secondary">
          {message}
        </Typography>
      </Stack>
    </Box>
  );
}
