import { Link as RouterLink } from 'react-router-dom';
import ArrowBackRoundedIcon from '@mui/icons-material/ArrowBackRounded';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';

import PageHeader from './PageHeader';
import SectionCard from './SectionCard';
import EmptyState from '../feedback/EmptyState';
import { brandColors } from '../../theme/palette';
import { useAuth } from '../../features/auth/hooks/useAuth';
import { findNavItemByPath } from '../layout/navigationConfig';

export default function ModulePlaceholderPage({ path }) {
  const { can } = useAuth();
  const navItem = findNavItemByPath(path);

  if (!navItem) {
    return (
      <SectionCard>
        <EmptyState
          title="Module not found"
          description="The requested CRM route does not exist in this workspace."
          action={
            <Button component={RouterLink} to="/dashboard" variant="contained">
              Back to Dashboard
            </Button>
          }
        />
      </SectionCard>
    );
  }

  const isAuthorized = can(navItem.permission);

  if (!isAuthorized) {
    return (
      <Box>
        <PageHeader
          title={navItem.label}
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: navItem.label },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description={`Your current account role does not include permission to access ${navItem.label}. Contact an administrator if you need access.`}
            action={
              <Button
                component={RouterLink}
                to="/dashboard"
                variant="outlined"
                startIcon={<ArrowBackRoundedIcon />}
              >
                Return to Dashboard
              </Button>
            }
          />
        </SectionCard>
      </Box>
    );
  }

  const Icon = navItem.icon;

  return (
    <Box>
      <PageHeader
        title={navItem.label}
        subtitle={navItem.description}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: navItem.label },
        ]}
        actions={
          navItem.phaseLabel ? (
            <Chip
              label={`Roadmap: ${navItem.phaseLabel}`}
              size="small"
              sx={{
                bgcolor: brandColors.lightLavender,
                color: brandColors.deepPlum,
                fontWeight: 600,
              }}
            />
          ) : null
        }
      />

      <SectionCard>
        <EmptyState
          icon={Icon}
          title={`${navItem.label} Module Ready for Integration`}
          description="This route and navigation item are wired into the authenticated CRM shell. CRUD views, filters, and live backend workflows will be implemented in the upcoming module task."
          action={
            <Stack direction="row" spacing={1.5}>
              <Button
                component={RouterLink}
                to="/dashboard"
                variant="outlined"
                startIcon={<ArrowBackRoundedIcon />}
              >
                Back to Dashboard
              </Button>
            </Stack>
          }
        />
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ display: 'block', textAlign: 'center', mt: -1, pb: 1 }}
        >
          Route: <code>{navItem.path}</code>
        </Typography>
      </SectionCard>
    </Box>
  );
}
