import { Link as RouterLink } from 'react-router-dom';
import { Box, Breadcrumbs, Link, Stack, Typography } from '@mui/material';
import NavigateNextIcon from '@mui/icons-material/NavigateNext';

export default function PageHeader({ title, subtitle, breadcrumbs = [], actions }) {
  return (
    <Stack
      direction={{ xs: 'column', sm: 'row' }}
      justifyContent="space-between"
      alignItems={{ xs: 'flex-start', sm: 'center' }}
      spacing={2}
      sx={{ mb: 3 }}
    >
      <Box>
        {breadcrumbs.length > 0 && (
          <Breadcrumbs
            separator={<NavigateNextIcon fontSize="small" />}
            aria-label="breadcrumb"
            sx={{ mb: 0.75 }}
          >
            {breadcrumbs.map((crumb, index) => {
              const label = typeof crumb === 'string' ? crumb : crumb?.label;
              const to = typeof crumb === 'object' ? crumb?.to : null;
              if (to) {
                return (
                  <Link
                    key={`${label}-${index}`}
                    component={RouterLink}
                    to={to}
                    variant="caption"
                    color="text.secondary"
                    underline="hover"
                  >
                    {label}
                  </Link>
                );
              }
              return (
                <Typography key={`${label}-${index}`} variant="caption" color="text.secondary">
                  {label}
                </Typography>
              );
            })}
          </Breadcrumbs>
        )}
        <Typography variant="h2" component="h1" color="text.primary">
          {title}
        </Typography>
        {subtitle && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            {subtitle}
          </Typography>
        )}
      </Box>
      {actions && <Box>{actions}</Box>}
    </Stack>
  );
}
