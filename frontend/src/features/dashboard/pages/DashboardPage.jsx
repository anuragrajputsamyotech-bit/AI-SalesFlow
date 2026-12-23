import { Link as RouterLink } from 'react-router-dom';
import ArrowForwardRoundedIcon from '@mui/icons-material/ArrowForwardRounded';
import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import ContactsOutlinedIcon from '@mui/icons-material/ContactsOutlined';
import ManageAccountsOutlinedIcon from '@mui/icons-material/ManageAccountsOutlined';
import TimelineOutlinedIcon from '@mui/icons-material/TimelineOutlined';
import TrackChangesOutlinedIcon from '@mui/icons-material/TrackChangesOutlined';
import TravelExploreOutlinedIcon from '@mui/icons-material/TravelExploreOutlined';
import VerifiedUserOutlinedIcon from '@mui/icons-material/VerifiedUserOutlined';
import {
  Box,
  Button,
  Chip,
  Grid2 as Grid,
  Stack,
  Typography,
} from '@mui/material';

import PageHeader from '../../../components/common/PageHeader';
import SectionCard from '../../../components/common/SectionCard';
import EmptyState from '../../../components/feedback/EmptyState';
import { brandColors } from '../../../theme/palette';
import { formatRoleLabel, PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import OverviewMetricCard from '../components/OverviewMetricCard';
import PipelineOverviewCard from '../components/PipelineOverviewCard';

export default function DashboardPage() {
  const { user, can } = useAuth();

  const quickModules = [
    {
      label: 'Leads Workspace',
      path: '/leads',
      description: 'Manage prospect pipeline, qualification, and ownership.',
      icon: TrackChangesOutlinedIcon,
      visible: can(PERMISSIONS.LEADS_READ),
    },
    {
      label: 'Companies Directory',
      path: '/companies',
      description: 'Organize target client organizations and domain records.',
      icon: BusinessOutlinedIcon,
      visible: can(PERMISSIONS.COMPANIES_READ),
    },
    {
      label: 'Contacts',
      path: '/contacts',
      description: 'Review key decision-makers linked to active accounts.',
      icon: ContactsOutlinedIcon,
      visible: can(PERMISSIONS.CONTACTS_READ),
    },
    {
      label: 'AI Prospect Research',
      path: '/research',
      description: 'Upcoming research assistant for technical discovery.',
      icon: TravelExploreOutlinedIcon,
      visible: can(PERMISSIONS.LEADS_READ),
    },
    {
      label: 'User Management',
      path: '/users',
      description: 'Administer employee accounts and role access.',
      icon: ManageAccountsOutlinedIcon,
      visible: can(PERMISSIONS.USERS_READ),
    },
  ].filter((item) => item.visible);

  return (
    <Box>
      <PageHeader
        title="Sales Workspace Overview"
        subtitle="Authenticated CRM shell ready for Leads, Companies, Contacts, and AI Sales Intelligence modules."
        actions={
          <Chip
            icon={<VerifiedUserOutlinedIcon fontSize="small" />}
            label={`${formatRoleLabel(user?.role)} Session Active`}
            sx={{
              bgcolor: brandColors.lightLavender,
              color: brandColors.deepPlum,
              fontWeight: 600,
              px: 0.75,
            }}
          />
        }
      />

      <Stack spacing={3}>
        {/* Account welcome banner */}
        <SectionCard
          contentSx={{
            p: { xs: 2.5, sm: 3 },
            background: `linear-gradient(135deg, ${brandColors.charcoal} 0%, ${brandColors.deepPlum} 100%)`,
            color: '#FFFFFF',
          }}
        >
          <Stack
            direction={{ xs: 'column', md: 'row' }}
            alignItems={{ xs: 'flex-start', md: 'center' }}
            justifyContent="space-between"
            spacing={2}
          >
            <Box>
              <Typography variant="overline" sx={{ color: brandColors.mutedLilac, letterSpacing: '0.08em' }}>
                Internal Revenue Operations
              </Typography>
              <Typography variant="h5" fontWeight={700} sx={{ mt: 0.5, color: '#FFFFFF' }}>
                Welcome back, {user?.full_name || 'Team Member'}
              </Typography>
              <Typography variant="body2" sx={{ mt: 0.75, color: 'rgba(255,255,255,0.78)', maxWidth: 680 }}>
                Signed in as {user?.email}. Your navigation and workspace modules adapt to your{' '}
                {formatRoleLabel(user?.role)} role while backend endpoints enforce authoritative RBAC.
              </Typography>
            </Box>

            <Button
              component={RouterLink}
              to="/leads"
              variant="contained"
              endIcon={<ArrowForwardRoundedIcon />}
              sx={{
                bgcolor: brandColors.lightLavender,
                color: brandColors.charcoal,
                flexShrink: 0,
                '&:hover': {
                  bgcolor: '#FFFFFF',
                },
              }}
            >
              Open Leads Workspace
            </Button>
          </Stack>
        </SectionCard>

        {/* Empty-state KPI summary strip (no synthetic CRM metrics) */}
        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
            <OverviewMetricCard
              title="Active Leads"
              value="--"
              statusLabel="Not connected"
              helperText="Connects to GET /api/v1/leads in the Lead Management UI phase."
              icon={TrackChangesOutlinedIcon}
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
            <OverviewMetricCard
              title="Client Companies"
              value="--"
              statusLabel="Not connected"
              helperText="Connects to GET /api/v1/companies for account tracking."
              icon={BusinessOutlinedIcon}
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
            <OverviewMetricCard
              title="Verified Contacts"
              value="--"
              statusLabel="Not connected"
              helperText="Connects to GET /api/v1/contacts for stakeholder records."
              icon={ContactsOutlinedIcon}
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
            <OverviewMetricCard
              title="Follow-ups Due"
              value="--"
              statusLabel="Not connected"
              helperText="Connects to lead activity and reminder schedules."
              icon={TimelineOutlinedIcon}
            />
          </Grid>
        </Grid>

        {/* Main workspace panels */}
        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, lg: 7 }}>
            <PipelineOverviewCard />
          </Grid>

          <Grid size={{ xs: 12, lg: 5 }}>
            <SectionCard
              title="Recent Activity Feed"
              subtitle="Chronological calls, emails, and deal updates across assigned leads."
              sx={{ height: '100%' }}
            >
              <EmptyState
                compact
                icon={TimelineOutlinedIcon}
                title="No activity logs loaded"
                description="Lead activity timelines are persisted in PostgreSQL and will appear here once the Leads and Activities UI views are connected."
              />
            </SectionCard>
          </Grid>
        </Grid>

        {/* Quick module directory */}
        <SectionCard
          title="CRM Modules"
          subtitle="Structured module routes ready for incremental implementation."
        >
          <Grid container spacing={2}>
            {quickModules.map((mod) => {
              const Icon = mod.icon;
              return (
                <Grid key={mod.path} size={{ xs: 12, sm: 6, md: 4 }}>
                  <Box
                    component={RouterLink}
                    to={mod.path}
                    sx={{
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      height: '100%',
                      p: 2,
                      borderRadius: 1.5,
                      border: `1px solid ${brandColors.borderSubtle}`,
                      bgcolor: brandColors.workspaceBg,
                      textDecoration: 'none',
                      color: 'inherit',
                      transition: 'border-color 150ms ease, background-color 150ms ease',
                      '&:hover': {
                        borderColor: brandColors.deepPlum,
                        bgcolor: '#FFFFFF',
                      },
                    }}
                  >
                    <Stack direction="row" spacing={1.5} alignItems="flex-start">
                      <Box
                        sx={{
                          width: 36,
                          height: 36,
                          borderRadius: 1.5,
                          bgcolor: brandColors.lightLavender,
                          color: brandColors.deepPlum,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          flexShrink: 0,
                        }}
                      >
                        <Icon fontSize="small" />
                      </Box>
                      <Box>
                        <Typography variant="subtitle2" fontWeight={700} color="text.primary">
                          {mod.label}
                        </Typography>
                        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.25 }}>
                          {mod.description}
                        </Typography>
                      </Box>
                    </Stack>
                  </Box>
                </Grid>
              );
            })}
          </Grid>
        </SectionCard>
      </Stack>
    </Box>
  );
}
