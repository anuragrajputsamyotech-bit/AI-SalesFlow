import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useFormik } from 'formik';
import * as Yup from 'yup';
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  IconButton,
  InputAdornment,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import Visibility from '@mui/icons-material/Visibility';
import VisibilityOff from '@mui/icons-material/VisibilityOff';

import { brandColors } from '../../../theme/palette';
import { APP_CONFIG } from '../../../utils/env';
import { useAuth } from '../hooks/useAuth';

const loginValidationSchema = Yup.object({
  email: Yup.string()
    .trim()
    .email('Enter a valid work email address.')
    .required('Work email is required.'),
  password: Yup.string().required('Password is required.'),
});

export default function LoginPage() {
  const { login, error, sessionMessage, clearError, isLoading } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const redirectTo = location.state?.from?.pathname || '/dashboard';

  const formik = useFormik({
    initialValues: {
      email: '',
      password: '',
    },
    validationSchema: loginValidationSchema,
    onSubmit: async (values) => {
      try {
        await login({
          email: values.email.trim(),
          password: values.password,
        });
        navigate(redirectTo, { replace: true });
      } catch {
        // Error state is stored in Redux auth slice and surfaced via Alert.
      }
    },
  });

  const handleFieldChange = (event) => {
    if (error || sessionMessage) {
      clearError();
    }
    formik.handleChange(event);
  };

  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'grid',
        gridTemplateColumns: { xs: '1fr', md: '420px 1fr' },
        bgcolor: 'background.default',
      }}
    >
      <Box
        sx={{
          display: { xs: 'none', md: 'flex' },
          flexDirection: 'column',
          justifyContent: 'space-between',
          p: 5,
          bgcolor: brandColors.charcoal,
          color: brandColors.white,
          borderRight: `1px solid ${brandColors.deepPlum}`,
        }}
      >
        <Box>
          <Stack direction="row" alignItems="center" spacing={1.5}>
            <Box
              sx={{
                width: 36,
                height: 36,
                borderRadius: 2,
                bgcolor: brandColors.deepPlum,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: brandColors.lightLavender,
              }}
            >
              <LockOutlinedIcon fontSize="small" />
            </Box>
            <Typography variant="h4" sx={{ color: brandColors.white }}>
              {APP_CONFIG.appName}
            </Typography>
          </Stack>

          <Typography
            variant="h2"
            sx={{ mt: 6, color: brandColors.white, fontWeight: 700 }}
          >
            Internal Revenue & Pipeline Workspace
          </Typography>
          <Typography
            variant="body1"
            sx={{ mt: 2, color: brandColors.mutedLilac, lineHeight: 1.65 }}
          >
            Centralize leads, client accounts, developer capacity matching, and
            human-approved outreach from one structured CRM.
          </Typography>
        </Box>

        <Box
          sx={{
            p: 2.5,
            borderRadius: 2,
            bgcolor: 'rgba(81, 35, 75, 0.28)',
            border: '1px solid rgba(195, 166, 198, 0.2)',
          }}
        >
          <Typography variant="subtitle2" sx={{ color: brandColors.lightLavender }}>
            Internal Access Only
          </Typography>
          <Typography
            variant="caption"
            sx={{ display: 'block', mt: 0.5, color: brandColors.mutedLilac }}
          >
            Accounts are provisioned by your system administrator. Sessions are
            protected with role-based permissions and token rotation.
          </Typography>
        </Box>
      </Box>

      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          p: { xs: 2.5, sm: 4 },
        }}
      >
        <Card sx={{ width: '100%', maxWidth: 440 }}>
          <CardContent sx={{ p: { xs: 3, sm: 4 } }}>
            <Stack spacing={0.75} sx={{ mb: 3 }}>
              <Typography
                variant="overline"
                sx={{ color: 'primary.main', fontWeight: 700, letterSpacing: 1 }}
              >
                {APP_CONFIG.appName}
              </Typography>
              <Typography variant="h2" component="h1" color="text.primary">
                Sign in to your account
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Enter your internal employee credentials to continue.
              </Typography>
            </Stack>

            {sessionMessage && !error && (
              <Alert severity="info" sx={{ mb: 2.5 }}>
                {sessionMessage}
              </Alert>
            )}

            {error && (
              <Alert severity="error" sx={{ mb: 2.5 }} role="alert">
                {error}
              </Alert>
            )}

            <Box component="form" onSubmit={formik.handleSubmit} noValidate>
              <Stack spacing={2.25}>
                <TextField
                  id="email"
                  name="email"
                  label="Work Email"
                  type="email"
                  autoComplete="email"
                  autoFocus
                  fullWidth
                  value={formik.values.email}
                  onChange={handleFieldChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.email && Boolean(formik.errors.email)}
                  helperText={formik.touched.email && formik.errors.email}
                  disabled={isLoading}
                />

                <TextField
                  id="password"
                  name="password"
                  label="Password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  fullWidth
                  value={formik.values.password}
                  onChange={handleFieldChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.password && Boolean(formik.errors.password)}
                  helperText={formik.touched.password && formik.errors.password}
                  disabled={isLoading}
                  slotProps={{
                    input: {
                      endAdornment: (
                        <InputAdornment position="end">
                          <IconButton
                            aria-label={showPassword ? 'Hide password' : 'Show password'}
                            onClick={() => setShowPassword((prev) => !prev)}
                            onMouseDown={(event) => event.preventDefault()}
                            edge="end"
                            size="small"
                          >
                            {showPassword ? (
                              <VisibilityOff fontSize="small" />
                            ) : (
                              <Visibility fontSize="small" />
                            )}
                          </IconButton>
                        </InputAdornment>
                      ),
                    },
                  }}
                />

                <Button
                  type="submit"
                  variant="contained"
                  color="primary"
                  size="large"
                  fullWidth
                  disabled={isLoading}
                  sx={{ mt: 0.5 }}
                >
                  {isLoading ? (
                    <Stack direction="row" alignItems="center" spacing={1}>
                      <CircularProgress size={18} color="inherit" />
                      <span>Signing in...</span>
                    </Stack>
                  ) : (
                    'Sign in'
                  )}
                </Button>
              </Stack>
            </Box>
          </CardContent>
        </Card>
      </Box>
    </Box>
  );
}
