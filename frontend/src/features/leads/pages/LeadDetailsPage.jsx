import { useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import ArrowBackRoundedIcon from '@mui/icons-material/ArrowBackRounded';
import AssignmentIndOutlinedIcon from '@mui/icons-material/AssignmentIndOutlined';
import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import ContactsOutlinedIcon from '@mui/icons-material/ContactsOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import SwapHorizOutlinedIcon from '@mui/icons-material/SwapHorizOutlined';
import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Grid2 as Grid,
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
import LeadActivityTimeline from '../components/LeadActivityTimeline';
import LeadArchiveDialog from '../components/LeadArchiveDialog';
import LeadAssignDialog from '../components/LeadAssignDialog';
import LeadFormDialog from '../components/LeadFormDialog';
import LeadPriorityChip from '../components/LeadPriorityChip';
import LeadStatusChip from '../components/LeadStatusChip';
import LeadStatusDialog from '../components/LeadStatusDialog';
import {
  formatBudget,
  formatDateTime,
  formatLeadSourceLabel,
  formatShortId,
  TERMINAL_CLOSED_STATUSES,
} from '../constants/leadConstants';
import {
  useCompanyDetailQuery,
  useContactDetailQuery,
  useLeadDetailQuery,
  useLeadReferenceOptions,
} from '../hooks/useLeadsQueries';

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

export default function LeadDetailsPage() {
  const { leadId } = useParams();
  const { user, can } = useAuth();
  const canReadLeads = can(PERMISSIONS.LEADS_READ);
  const canUpdateLead = can(PERMISSIONS.LEADS_UPDATE);
  const canAssignLead = can(PERMISSIONS.LEADS_ASSIGN);
  const canTransitionLead = can(PERMISSIONS.LEADS_TRANSITION_STATUS);
  const canArchiveLead = can(PERMISSIONS.LEADS_ARCHIVE);

  const [editOpen, setEditOpen] = useState(false);
  const [statusOpen, setStatusOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const leadQuery = useLeadDetailQuery(leadId, { enabled: canReadLeads });
  const references = useLeadReferenceOptions();
  const {
    companyMap,
    contactMap,
    userMap,
    canReadCompanies,
    canReadContacts,
  } = references;

  const lead = leadQuery.data;

  const singleCompanyQuery = useCompanyDetailQuery(lead?.company_id, {
    enabled: Boolean(
      lead?.company_id && canReadCompanies && !companyMap.has(lead.company_id)
    ),
  });

  const singleContactQuery = useContactDetailQuery(lead?.primary_contact_id, {
    enabled: Boolean(
      lead?.primary_contact_id &&
        canReadContacts &&
        !contactMap.has(lead.primary_contact_id)
    ),
  });

  if (!canReadLeads) {
    return (
      <Box>
        <PageHeader
          title="Lead Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Leads', to: '/leads' },
            { label: 'Lead Details' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include leads:read access."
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

  if (leadQuery.isLoading) {
    return <LoadingState message="Loading lead details..." />;
  }

  if (leadQuery.isError || !lead) {
    const statusCode = leadQuery.error?.response?.status;
    const errorTitle =
      statusCode === 404
        ? 'Lead not found'
        : statusCode === 403
          ? 'Access denied'
          : 'Unable to load lead';
    return (
      <Box>
        <PageHeader
          title="Lead Details"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Leads', to: '/leads' },
            { label: 'Unavailable' },
          ]}
          actions={
            <Button
              component={RouterLink}
              to="/leads"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Leads
            </Button>
          }
        />
        <SectionCard>
          <ErrorState
            title={errorTitle}
            message={extractApiErrorMessage(
              leadQuery.error,
              'The requested lead could not be found or is outside your access scope.'
            )}
            onRetry={() => leadQuery.refetch()}
          />
        </SectionCard>
      </Box>
    );
  }

  const company = lead.company_id
    ? companyMap.get(lead.company_id) || singleCompanyQuery.data
    : null;
  const contact = lead.primary_contact_id
    ? contactMap.get(lead.primary_contact_id) || singleContactQuery.data
    : null;

  const resolveUserDisplay = (userId) => {
    if (!userId) {
      return 'Unassigned';
    }
    const matched = userMap.get(userId);
    if (matched) {
      return `${matched.full_name} (${matched.email})`;
    }
    if (user?.id === userId) {
      return `${user.full_name} (${user.email})`;
    }
    return `User ${formatShortId(userId)}`;
  };

  const isTerminal = TERMINAL_CLOSED_STATUSES.has(lead.status);

  const handleActionSuccess = (_, message) => {
    setFeedback({ severity: 'success', message });
  };

  return (
    <Box>
      <PageHeader
        title={lead.title}
        subtitle={`Lead ID: ${lead.id}`}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Leads', to: '/leads' },
          { label: lead.title },
        ]}
        actions={
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button
              component={RouterLink}
              to="/leads"
              variant="outlined"
              startIcon={<ArrowBackRoundedIcon />}
            >
              Back to Leads
            </Button>

            {canUpdateLead && !lead.is_archived && (
              <Button
                variant="outlined"
                startIcon={<EditOutlinedIcon />}
                onClick={() => setEditOpen(true)}
              >
                Edit
              </Button>
            )}

            {canTransitionLead && !lead.is_archived && !isTerminal && (
              <Button
                variant="outlined"
                startIcon={<SwapHorizOutlinedIcon />}
                onClick={() => setStatusOpen(true)}
              >
                Update Status
              </Button>
            )}

            {canAssignLead && !lead.is_archived && (
              <Button
                variant="outlined"
                startIcon={<AssignmentIndOutlinedIcon />}
                onClick={() => setAssignOpen(true)}
              >
                Assign
              </Button>
            )}

            {canArchiveLead && !lead.is_archived && (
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
        {lead.is_archived && (
          <Alert severity="warning">
            This lead is archived and read-only. Updates, status transitions, assignment,
            and new manual activities are disabled.
          </Alert>
        )}

        <Grid container spacing={2.5}>
          {/* Lead Overview & Qualification */}
          <Grid size={{ xs: 12, lg: 8 }}>
            <SectionCard
              title="Lead Overview"
              action={
                <Stack direction="row" spacing={1} alignItems="center">
                  <LeadStatusChip status={lead.status} size="medium" />
                  <LeadPriorityChip priority={lead.priority} size="medium" />
                  {lead.is_archived && <Chip label="Archived" size="small" />}
                </Stack>
              }
            >
              <Stack spacing={2.5}>
                <Box>
                  <Typography variant="caption" color="text.secondary" display="block">
                    Description & Notes
                  </Typography>
                  <Typography
                    variant="body2"
                    color={lead.description ? 'text.primary' : 'text.secondary'}
                    sx={{ mt: 0.5, whiteSpace: 'pre-line' }}
                  >
                    {lead.description || 'No description provided for this lead.'}
                  </Typography>
                </Box>

                <Divider />

                <Grid container spacing={2.5}>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Estimated Budget"
                      value={formatBudget(lead.estimated_budget, lead.currency)}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow label="Currency" value={lead.currency || 'USD'} />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Acquisition Source"
                      value={formatLeadSourceLabel(lead.source)}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Next Follow-up"
                      value={formatDateTime(lead.next_follow_up_at)}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Last Activity"
                      value={formatDateTime(lead.last_activity_at)}
                    />
                  </Grid>
                  <Grid size={{ xs: 12, sm: 6, md: 4 }}>
                    <InfoRow
                      label="Assigned Employee"
                      value={resolveUserDisplay(lead.assigned_to_id)}
                    />
                  </Grid>
                </Grid>

                {(lead.close_reason || lead.closed_at) && (
                  <>
                    <Divider />
                    <Box
                      sx={{
                        p: 1.75,
                        borderRadius: 1.5,
                        bgcolor: brandColors.workspaceBg,
                        border: `1px solid ${brandColors.borderSubtle}`,
                      }}
                    >
                      <Grid container spacing={2}>
                        <Grid size={{ xs: 12, sm: 8 }}>
                          <InfoRow
                            label="Close Reason"
                            value={lead.close_reason || '—'}
                          />
                        </Grid>
                        <Grid size={{ xs: 12, sm: 4 }}>
                          <InfoRow
                            label="Closed At"
                            value={formatDateTime(lead.closed_at)}
                          />
                        </Grid>
                      </Grid>
                    </Box>
                  </>
                )}
              </Stack>
            </SectionCard>
          </Grid>

          {/* Company, Contact & Audit Metadata */}
          <Grid size={{ xs: 12, lg: 4 }}>
            <Stack spacing={2.5}>
              <SectionCard title="Account & Contact">
                <Stack spacing={2}>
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
                      <Typography variant="caption" color="text.secondary">
                        Company
                      </Typography>
                      <Typography variant="body2" fontWeight={600}>
                        {company
                          ? company.name
                          : lead.company_id
                            ? `Company ${formatShortId(lead.company_id)}`
                            : 'No company linked'}
                      </Typography>
                      {company?.domain && (
                        <Typography variant="caption" color="text.secondary" display="block">
                          {company.domain}
                        </Typography>
                      )}
                      {company?.industry && (
                        <Typography variant="caption" color="text.secondary" display="block">
                          {company.industry}
                        </Typography>
                      )}
                    </Box>
                  </Stack>

                  <Divider />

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
                      <ContactsOutlinedIcon fontSize="small" />
                    </Box>
                    <Box minWidth={0}>
                      <Typography variant="caption" color="text.secondary">
                        Primary Contact
                      </Typography>
                      <Typography variant="body2" fontWeight={600}>
                        {contact
                          ? contact.full_name
                          : lead.primary_contact_id
                            ? `Contact ${formatShortId(lead.primary_contact_id)}`
                            : 'No primary contact linked'}
                      </Typography>
                      {contact?.job_title && (
                        <Typography variant="caption" color="text.secondary" display="block">
                          {contact.job_title}
                        </Typography>
                      )}
                      {contact?.email && (
                        <Typography variant="caption" color="text.secondary" display="block">
                          {contact.email}
                        </Typography>
                      )}
                      {contact?.phone && (
                        <Typography variant="caption" color="text.secondary" display="block">
                          {contact.phone}
                        </Typography>
                      )}
                    </Box>
                  </Stack>
                </Stack>
              </SectionCard>

              <SectionCard title="Record Metadata">
                <Stack spacing={1.75}>
                  <InfoRow
                    label="Created By"
                    value={resolveUserDisplay(lead.created_by_id)}
                  />
                  <InfoRow label="Created At" value={formatDateTime(lead.created_at)} />
                  <InfoRow label="Last Updated" value={formatDateTime(lead.updated_at)} />
                </Stack>
              </SectionCard>
            </Stack>
          </Grid>
        </Grid>

        {/* Append-only LeadActivity Timeline */}
        <LeadActivityTimeline
          lead={lead}
          userMap={userMap}
          onActivityAdded={() =>
            setFeedback({ severity: 'success', message: 'Activity logged.' })
          }
        />
      </Stack>

      <LeadFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        lead={lead}
        references={references}
        onSuccess={handleActionSuccess}
      />

      <LeadStatusDialog
        open={statusOpen}
        onClose={() => setStatusOpen(false)}
        lead={lead}
        onSuccess={handleActionSuccess}
      />

      <LeadAssignDialog
        open={assignOpen}
        onClose={() => setAssignOpen(false)}
        lead={lead}
        references={references}
        onSuccess={handleActionSuccess}
      />

      <LeadArchiveDialog
        open={archiveOpen}
        onClose={() => setArchiveOpen(false)}
        lead={lead}
        onSuccess={handleActionSuccess}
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
