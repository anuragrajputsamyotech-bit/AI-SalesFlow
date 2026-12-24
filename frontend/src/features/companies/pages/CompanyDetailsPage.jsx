import { useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import ArrowBackRoundedIcon from '@mui/icons-material/ArrowBackRounded';
import ContactsOutlinedIcon from '@mui/icons-material/ContactsOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import TrackChangesOutlinedIcon from '@mui/icons-material/TrackChangesOutlined';
import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Grid2 as Grid,
  Link,
  Snackbar,
  Stack,
  Typography,
} from '@mui/material';

import PageHeader from '../../../components/common/PageHeader';
import SectionCard from '../../../components/common/SectionCard';
import EmptyState from '../../../components/feedback/EmptyState';
import ErrorState from '../../../components/feedback/ErrorState';
import LoadingState from '../../../components/feedback/LoadingState';
import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { brandColors } from '../../../theme/palette';
import { PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import CompanyArchiveDialog from '../components/CompanyArchiveDialog';
import CompanyFormDialog from '../components/CompanyFormDialog';
import CompanySizeChip from '../components/CompanySizeChip';
import { formatDateTime, formatShortId } from '../constants/companyConstants';
import {
  useCompanyContactsQuery,
  useCompanyDetailQuery,
  useCompanyLeadsQuery,
  useCompanyUserMap,
} from '../hooks/useCompaniesQueries';

function InfoRow({ label, value }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary" display="block">
        {label}
      </Typography>
      <Typography variant="body2" fontWeight={600} color="text.primary" sx={{ mt: 0.25 }}>
        {value}
      </Typography>
    </Box>
  );
}

export default function CompanyDetailsPage() {
  const { companyId } = useParams();
  const { user, can } = useAuth();
  const canReadCompanies = can(PERMISSIONS.COMPANIES_READ);
  const canUpdateCompany = can(PERMISSIONS.COMPANIES_UPDATE);
  const canArchiveCompany = can(PERMISSIONS.COMPANIES_ARCHIVE);
  const canReadContacts = can(PERMISSIONS.CONTACTS_READ);
  const canReadLeads = can(PERMISSIONS.LEADS_READ);

  const [editOpen, setEditOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const companyQuery = useCompanyDetailQuery(companyId, { enabled: canReadCompanies });
  const contactsQuery = useCompanyContactsQuery(companyId, {
    enabled: canReadCompanies && canReadContacts,
  });
  const leadsQuery = useCompanyLeadsQuery(companyId, {
    enabled: canReadCompanies && canReadLeads,
  });
  const { userMap } = useCompanyUserMap();

  if (!canReadCompanies) {
    return (
      <Box>
        <PageHeader
          title="Company Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Companies', to: '/companies' },
            { label: 'Company Details' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include companies:read access."
            action={
              <Button component={RouterLink} to="/dashboard" variant="outlined">
                Return to Dashboard
              </Button>
            }
          />
        </SectionCard>
      </Box>
    );
  }

  if (companyQuery.isLoading) {
    return <LoadingState message="Loading company details..." />;
  }

  const company = companyQuery.data;
  if (companyQuery.isError || !company) {
    const statusCode = companyQuery.error?.response?.status;
    return (
      <Box>
        <PageHeader
          title="Company Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Companies', to: '/companies' },
            { label: 'Unavailable' },
          ]}
          actions={
            <Button
              component={RouterLink}
              to="/companies"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Companies
            </Button>
          }
        />
        <SectionCard>
          <ErrorState
            title={
              statusCode === 404
                ? 'Company not found'
                : statusCode === 403
                  ? 'Access denied'
                  : 'Unable to load company'
            }
            message={extractApiErrorMessage(
              companyQuery.error,
              'The requested company could not be found or is outside your access scope.'
            )}
            onRetry={() => companyQuery.refetch()}
          />
        </SectionCard>
      </Box>
    );
  }

  const resolveCreator = (creatorId) => {
    if (!creatorId) {
      return '—';
    }
    const matched = userMap.get(creatorId);
    if (matched) {
      return `${matched.full_name} (${matched.email})`;
    }
    if (user?.id === creatorId) {
      return `${user.full_name} (${user.email})`;
    }
    return `User ${formatShortId(creatorId)}`;
  };

  const contacts = contactsQuery.data?.items || [];
  const leads = leadsQuery.data?.items || [];

  return (
    <Box>
      <PageHeader
        title={company.name}
        subtitle={`Company ID: ${company.id}`}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Companies', to: '/companies' },
          { label: company.name },
        ]}
        actions={
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button
              component={RouterLink}
              to="/companies"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Companies
            </Button>

            {canUpdateCompany && !company.is_archived && (
              <Button
                variant="outlined"
                startIcon={<EditOutlinedIcon />}
                onClick={() => setEditOpen(true)}
              >
                Edit
              </Button>
            )}

            {canArchiveCompany && !company.is_archived && (
              <Button
                variant="outlined"
                color="error"
                startIcon={<ArchiveOutlinedIcon />}
                onClick={() => setArchiveOpen(true)}
              >
                Archive
              </Button>
            )}
          </Stack>
        }
      />

      <Stack spacing={2.5}>
        {company.is_archived && (
          <Alert severity="warning">
            This company is archived and read-only. Updates and new associations are
            disabled while existing linked records remain visible.
          </Alert>
        )}

        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, lg: 8 }}>
            <SectionCard
              title="Organization Profile"
              action={
                <Stack direction="row" spacing={1} alignItems="center">
                  {company.company_size && (
                    <CompanySizeChip companySize={company.company_size} size="medium" />
                  )}
                  {company.is_archived && <Chip label="Archived" size="small" />}
                </Stack>
              }
            >
              <Stack spacing={2.5}>
                <Box>
                  <Typography variant="caption" color="text.secondary" display="block">
                    Description
                  </Typography>
                  <Typography
                    variant="body2"
                    color={company.description ? 'text.primary' : 'text.secondary'}
                    sx={{ mt: 0.5, whiteSpace: 'pre-line' }}
                  >
                    {company.description || 'No description provided for this company.'}
                  </Typography>
                </Box>

                <Divider />

                <Grid container spacing={2.5}>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow label="Domain" value={company.domain || '—'} />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow label="Industry" value={company.industry || '—'} />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Location"
                      value={
                        [company.city, company.country].filter(Boolean).join(', ') || '—'
                      }
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6 }}>
                    <InfoRow
                      label="Website"
                      value={
                        company.website ? (
                          <Link
                            href={company.website}
                            target="_blank"
                            rel="noopener noreferrer"
                            underline="hover"
                          >
                            {company.website}
                          </Link>
                        ) : (
                          '—'
                        )
                      }
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6 }}>
                    <InfoRow
                      label="LinkedIn"
                      value={
                        company.linkedin_url ? (
                          <Link
                            href={company.linkedin_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            underline="hover"
                          >
                            {company.linkedin_url}
                          </Link>
                        ) : (
                          '—'
                        )
                      }
                    />
                  </Grid>
                </Grid>
              </Stack>
            </SectionCard>
          </Grid>

          <Grid size={{ xs: 12, lg: 4 }}>
            <SectionCard title="Record Metadata" sx={{ height: '100%' }}>
              <Stack spacing={1.75}>
                <InfoRow
                  label="Created By"
                  value={resolveCreator(company.created_by_id)}
                />
                <InfoRow label="Created At" value={formatDateTime(company.created_at)} />
                <InfoRow
                  label="Last Updated"
                  value={formatDateTime(company.updated_at)}
                />
              </Stack>
            </SectionCard>
          </Grid>
        </Grid>

        {/* Associated Contacts & Leads */}
        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, lg: 6 }}>
            <SectionCard
              title="Associated Contacts"
              subtitle={
                canReadContacts
                  ? `${contactsQuery.data?.total ?? 0} active contact(s) linked to this company.`
                  : undefined
              }
            >
              {!canReadContacts ? (
                <Alert severity="info">
                  Viewing associated contacts requires `contacts:read` permission.
                </Alert>
              ) : contactsQuery.isLoading ? (
                <LoadingState message="Loading associated contacts..." />
              ) : contactsQuery.isError ? (
                <ErrorState
                  title="Unable to load contacts"
                  message={extractApiErrorMessage(contactsQuery.error)}
                  onRetry={() => contactsQuery.refetch()}
                />
              ) : contacts.length === 0 ? (
                <EmptyState
                  compact
                  icon={ContactsOutlinedIcon}
                  title="No active contacts linked"
                  description="Contacts linked to this company will appear here."
                />
              ) : (
                <Stack spacing={1.5}>
                  {contacts.map((contact) => (
                    <Box
                      key={contact.id}
                      sx={{
                        p: 1.5,
                        borderRadius: 1.5,
                        border: `1px solid ${brandColors.borderSubtle}`,
                        bgcolor: brandColors.workspaceBg,
                      }}
                    >
                      <Stack
                        direction="row"
                        justifyContent="space-between"
                        alignItems="center"
                        spacing={1}
                      >
                        <Box minWidth={0}>
                          <Typography
                            component={RouterLink}
                            to={`/contacts/${contact.id}`}
                            variant="body2"
                            fontWeight={700}
                            sx={{
                              color: brandColors.deepPlum,
                              textDecoration: 'none',
                              '&:hover': { textDecoration: 'underline' },
                            }}
                          >
                            {contact.full_name}
                          </Typography>
                          <Typography variant="caption" color="text.secondary" display="block">
                            {[contact.job_title, contact.email, contact.phone]
                              .filter(Boolean)
                              .join(' · ') || 'No contact details'}
                          </Typography>
                        </Box>
                        {contact.is_primary && (
                          <Chip
                            label="Primary"
                            size="small"
                            sx={{
                              bgcolor: brandColors.lightLavender,
                              color: brandColors.deepPlum,
                              fontWeight: 600,
                            }}
                          />
                        )}
                      </Stack>
                    </Box>
                  ))}
                </Stack>
              )}
            </SectionCard>
          </Grid>

          <Grid size={{ xs: 12, lg: 6 }}>
            <SectionCard
              title="Associated Leads"
              subtitle={
                canReadLeads
                  ? `${leadsQuery.data?.total ?? 0} active lead(s) linked to this company.`
                  : undefined
              }
            >
              {!canReadLeads ? (
                <Alert severity="info">
                  Viewing associated leads requires `leads:read` permission.
                </Alert>
              ) : leadsQuery.isLoading ? (
                <LoadingState message="Loading associated leads..." />
              ) : leadsQuery.isError ? (
                <ErrorState
                  title="Unable to load leads"
                  message={extractApiErrorMessage(leadsQuery.error)}
                  onRetry={() => leadsQuery.refetch()}
                />
              ) : leads.length === 0 ? (
                <EmptyState
                  compact
                  icon={TrackChangesOutlinedIcon}
                  title="No active leads linked"
                  description="Sales leads referencing this company will appear here."
                />
              ) : (
                <Stack spacing={1.5}>
                  {leads.map((lead) => (
                    <Box
                      key={lead.id}
                      sx={{
                        p: 1.5,
                        borderRadius: 1.5,
                        border: `1px solid ${brandColors.borderSubtle}`,
                        bgcolor: brandColors.workspaceBg,
                      }}
                    >
                      <Stack
                        direction="row"
                        justifyContent="space-between"
                        alignItems="center"
                        spacing={1}
                      >
                        <Box minWidth={0}>
                          <Typography
                            component={RouterLink}
                            to={`/leads/${lead.id}`}
                            variant="body2"
                            fontWeight={700}
                            sx={{
                              color: brandColors.deepPlum,
                              textDecoration: 'none',
                              '&:hover': { textDecoration: 'underline' },
                            }}
                          >
                            {lead.title}
                          </Typography>
                          <Typography variant="caption" color="text.secondary" display="block">
                            Priority: {lead.priority} · Updated {formatDateTime(lead.updated_at)}
                          </Typography>
                        </Box>
                        <Chip
                          label={lead.status.replaceAll('_', ' ')}
                          size="small"
                          sx={{
                            textTransform: 'capitalize',
                            bgcolor: brandColors.lightLavender,
                            color: brandColors.deepPlum,
                          }}
                        />
                      </Stack>
                    </Box>
                  ))}
                </Stack>
              )}
            </SectionCard>
          </Grid>
        </Grid>
      </Stack>

      <CompanyFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        company={company}
        onSuccess={(_, message) =>
          setFeedback({ severity: 'success', message })
        }
      />

      <CompanyArchiveDialog
        open={archiveOpen}
        onClose={() => setArchiveOpen(false)}
        company={company}
        onSuccess={(_, message) =>
          setFeedback({ severity: 'success', message })
        }
      />

      <Snackbar
        open={Boolean(feedback)}
        autoHideDuration={4000}
        onClose={() => setFeedback(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        {feedback ? (
          <Alert
            severity={feedback.severity}
            onClose={() => setFeedback(null)}
            variant="filled"
          >
            {feedback.message}
          </Alert>
        ) : undefined}
      </Snackbar>
    </Box>
  );
}
