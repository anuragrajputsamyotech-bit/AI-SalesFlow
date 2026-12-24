import { useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import ArrowBackRoundedIcon from '@mui/icons-material/ArrowBackRounded';
import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import TrackChangesOutlinedIcon from '@mui/icons-material/TrackChangesOutlined';
import {
  Alert,
  Avatar,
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
import ContactArchiveDialog from '../components/ContactArchiveDialog';
import ContactFormDialog from '../components/ContactFormDialog';
import {
  formatDateTime,
  formatShortId,
  getContactInitials,
} from '../constants/contactConstants';
import {
  useContactCompanyDetailQuery,
  useContactDetailQuery,
  useContactLeadsQuery,
  useContactReferenceOptions,
} from '../hooks/useContactsQueries';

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

export default function ContactDetailsPage() {
  const { contactId } = useParams();
  const { user, can } = useAuth();
  const canReadContacts = can(PERMISSIONS.CONTACTS_READ);
  const canUpdateContact = can(PERMISSIONS.CONTACTS_UPDATE);
  const canArchiveContact = can(PERMISSIONS.CONTACTS_ARCHIVE);
  const canReadLeads = can(PERMISSIONS.LEADS_READ);

  const [editOpen, setEditOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const contactQuery = useContactDetailQuery(contactId, { enabled: canReadContacts });
  const references = useContactReferenceOptions();
  const { companyMap, userMap, canReadCompanies } = references;

  const contact = contactQuery.data;

  const singleCompanyQuery = useContactCompanyDetailQuery(contact?.company_id, {
    enabled: Boolean(
      contact?.company_id &&
        canReadCompanies &&
        !companyMap.has(contact.company_id)
    ),
  });

  const leadsQuery = useContactLeadsQuery(contactId, {
    enabled: canReadContacts && canReadLeads,
  });

  if (!canReadContacts) {
    return (
      <Box>
        <PageHeader
          title="Contact Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Contacts', to: '/contacts' },
            { label: 'Contact Details' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include contacts:read access."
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

  if (contactQuery.isLoading) {
    return <LoadingState message="Loading contact details..." />;
  }

  if (contactQuery.isError || !contact) {
    const statusCode = contactQuery.error?.response?.status;
    return (
      <Box>
        <PageHeader
          title="Contact Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Contacts', to: '/contacts' },
            { label: 'Unavailable' },
          ]}
          actions={
            <Button
              component={RouterLink}
              to="/contacts"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Contacts
            </Button>
          }
        />
        <SectionCard>
          <ErrorState
            title={
              statusCode === 404
                ? 'Contact not found'
                : statusCode === 403
                  ? 'Access denied'
                  : 'Unable to load contact'
            }
            message={extractApiErrorMessage(
              contactQuery.error,
              'The requested contact could not be found or is outside your access scope.'
            )}
            onRetry={() => contactQuery.refetch()}
          />
        </SectionCard>
      </Box>
    );
  }

  const company = contact.company_id
    ? companyMap.get(contact.company_id) || singleCompanyQuery.data
    : null;
  const leads = leadsQuery.data?.items || [];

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

  return (
    <Box>
      <PageHeader
        title={contact.full_name}
        subtitle={`Contact ID: ${contact.id}`}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Contacts', to: '/contacts' },
          { label: contact.full_name },
        ]}
        actions={
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button
              component={RouterLink}
              to="/contacts"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Contacts
            </Button>

            {canUpdateContact && !contact.is_archived && (
              <Button
                variant="outlined"
                startIcon={<EditOutlinedIcon />}
                onClick={() => setEditOpen(true)}
              >
                Edit
              </Button>
            )}

            {canArchiveContact && !contact.is_archived && (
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
        {contact.is_archived && (
          <Alert severity="warning">
            This contact is archived and read-only. Updates are disabled while historical
            company and lead links remain preserved.
          </Alert>
        )}

        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, lg: 8 }}>
            <SectionCard
              title="Contact Profile"
              action={
                <Stack direction="row" spacing={1} alignItems="center">
                  {contact.is_primary && (
                    <Chip
                      label="Primary Contact"
                      size="small"
                      sx={{
                        bgcolor: brandColors.lightLavender,
                        color: brandColors.deepPlum,
                        fontWeight: 600,
                      }}
                    />
                  )}
                  {contact.is_archived && <Chip label="Archived" size="small" />}
                </Stack>
              }
            >
              <Stack spacing={2.5}>
                <Stack direction="row" spacing={2} alignItems="center">
                  <Avatar
                    sx={{
                      width: 48,
                      height: 48,
                      bgcolor: brandColors.deepPlum,
                      color: '#FFFFFF',
                      fontWeight: 700,
                    }}
                  >
                    {getContactInitials(contact.full_name)}
                  </Avatar>
                  <Box>
                    <Typography variant="h6" fontWeight={700}>
                      {contact.full_name}
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      {contact.job_title || 'No job title recorded'}
                    </Typography>
                  </Box>
                </Stack>

                <Divider />

                <Grid container spacing={2.5}>
                  <Grid size={{ xs: 12, sm: 6 }}>
                    <InfoRow label="Work Email" value={contact.email || '—'} />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6 }}>
                    <InfoRow label="Phone" value={contact.phone || '—'} />
                  </Grid>
                  <Grid size={{ xs: 12 }}>
                    <InfoRow
                      label="LinkedIn"
                      value={
                        contact.linkedin_url ? (
                          <Link
                            href={contact.linkedin_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            underline="hover"
                          >
                            {contact.linkedin_url}
                          </Link>
                        ) : (
                          '—'
                        )
                      }
                    />
                  </Grid>
                </Grid>

                <Divider />

                <Box>
                  <Typography variant="caption" color="text.secondary" display="block">
                    Notes
                  </Typography>
                  <Typography
                    variant="body2"
                    color={contact.notes ? 'text.primary' : 'text.secondary'}
                    sx={{ mt: 0.5, whiteSpace: 'pre-line' }}
                  >
                    {contact.notes || 'No notes recorded for this contact.'}
                  </Typography>
                </Box>
              </Stack>
            </SectionCard>
          </Grid>

          <Grid size={{ xs: 12, lg: 4 }}>
            <Stack spacing={2.5}>
              <SectionCard title="Company Association">
                <Stack direction="row" spacing={1.5} alignItems="flex-start">
                  <Box
                    sx={{
                      width: 34,
                      height: 34,
                      borderRadius: 1.5,
                      bgcolor: brandColors.lightLavender,
                      color: brandColors.deepPlum,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                    }}
                  >
                    <BusinessOutlinedIcon fontSize="small" />
                  </Box>
                  <Box minWidth={0}>
                    <Typography variant="caption" color="text.secondary" display="block">
                      Linked Company
                    </Typography>
                    {company ? (
                      <>
                        <Typography
                          component={RouterLink}
                          to={`/companies/${company.id}`}
                          variant="body2"
                          fontWeight={700}
                          sx={{
                            color: brandColors.deepPlum,
                            textDecoration: 'none',
                            '&:hover': { textDecoration: 'underline' },
                          }}
                        >
                          {company.name}
                        </Typography>
                        {company.domain && (
                          <Typography variant="caption" color="text.secondary" display="block">
                            {company.domain}
                          </Typography>
                        )}
                      </>
                    ) : contact.company_id ? (
                      <Typography variant="body2" fontWeight={600}>
                        Company {formatShortId(contact.company_id)}
                      </Typography>
                    ) : (
                      <Typography variant="body2" color="text.secondary">
                        Standalone contact (no company linked)
                      </Typography>
                    )}
                  </Box>
                </Stack>
              </SectionCard>

              <SectionCard title="Record Metadata">
                <Stack spacing={1.75}>
                  <InfoRow
                    label="Created By"
                    value={resolveCreator(contact.created_by_id)}
                  />
                  <InfoRow label="Created At" value={formatDateTime(contact.created_at)} />
                  <InfoRow
                    label="Last Updated"
                    value={formatDateTime(contact.updated_at)}
                  />
                </Stack>
              </SectionCard>
            </Stack>
          </Grid>
        </Grid>

        {/* Associated Leads */}
        <SectionCard
          title="Associated Leads"
          subtitle={
            canReadLeads
              ? `${leadsQuery.data?.total ?? 0} active lead(s) referencing this primary contact.`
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
              title="Unable to load associated leads"
              message={extractApiErrorMessage(leadsQuery.error)}
              onRetry={() => leadsQuery.refetch()}
            />
          ) : leads.length === 0 ? (
            <EmptyState
              compact
              icon={TrackChangesOutlinedIcon}
              title="No active leads linked"
              description="Leads designating this contact as primary contact will appear here."
            />
          ) : (
            <Grid container spacing={2}>
              {leads.map((lead) => (
                <Grid key={lead.id} size={{ xs: 12, md: 6 }}>
                  <Box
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
                </Grid>
              ))}
            </Grid>
          )}
        </SectionCard>
      </Stack>

      <ContactFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        contact={contact}
        references={references}
        onSuccess={(_, message) =>
          setFeedback({ severity: 'success', message })
        }
      />

      <ContactArchiveDialog
        open={archiveOpen}
        onClose={() => setArchiveOpen(false)}
        contact={contact}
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
