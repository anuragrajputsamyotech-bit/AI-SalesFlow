import { useState } from 'react';
import AddCommentOutlinedIcon from '@mui/icons-material/AddCommentOutlined';
import AssignmentIndOutlinedIcon from '@mui/icons-material/AssignmentIndOutlined';
import CallOutlinedIcon from '@mui/icons-material/CallOutlined';
import EditNoteOutlinedIcon from '@mui/icons-material/EditNoteOutlined';
import EmailOutlinedIcon from '@mui/icons-material/EmailOutlined';
import EventNoteOutlinedIcon from '@mui/icons-material/EventNoteOutlined';
import FlagOutlinedIcon from '@mui/icons-material/FlagOutlined';
import Inventory2OutlinedIcon from '@mui/icons-material/Inventory2Outlined';
import SwapHorizOutlinedIcon from '@mui/icons-material/SwapHorizOutlined';
import TimelineOutlinedIcon from '@mui/icons-material/TimelineOutlined';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  FormControl,
  Grid2 as Grid,
  InputLabel,
  MenuItem,
  Pagination,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { useFormik } from 'formik';

import SectionCard from '../../../components/common/SectionCard';
import EmptyState from '../../../components/feedback/EmptyState';
import ErrorState from '../../../components/feedback/ErrorState';
import LoadingState from '../../../components/feedback/LoadingState';
import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { brandColors } from '../../../theme/palette';
import { PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import {
  ALL_ACTIVITY_TYPE_OPTIONS,
  formatActivityTypeLabel,
  formatDateTime,
  formatShortId,
  MANUAL_ACTIVITY_TYPE_OPTIONS,
  toUtcIsoOrNull,
} from '../constants/leadConstants';
import {
  useCreateLeadActivityMutation,
  useLeadActivitiesQuery,
} from '../hooks/useLeadsQueries';
import { leadActivityValidationSchema } from '../schemas/leadSchemas';

function getActivityIcon(activityType) {
  switch (activityType) {
    case 'call':
      return CallOutlinedIcon;
    case 'email_logged':
    case 'whatsapp_logged':
      return EmailOutlinedIcon;
    case 'meeting':
    case 'follow_up':
      return EventNoteOutlinedIcon;
    case 'status_changed':
      return SwapHorizOutlinedIcon;
    case 'assignment_changed':
      return AssignmentIndOutlinedIcon;
    case 'lead_archived':
      return Inventory2OutlinedIcon;
    case 'lead_created':
      return FlagOutlinedIcon;
    case 'lead_updated':
      return EditNoteOutlinedIcon;
    default:
      return TimelineOutlinedIcon;
  }
}

export default function LeadActivityTimeline({ lead, userMap, onActivityAdded }) {
  const { user, can } = useAuth();
  const canReadActivities = can(PERMISSIONS.LEAD_ACTIVITIES_READ);
  const canCreateActivity = can(PERMISSIONS.LEAD_ACTIVITIES_CREATE);

  const [page, setPage] = useState(1);
  const [activityTypeFilter, setActivityTypeFilter] = useState('');
  const [sortOrder, setSortOrder] = useState('desc');
  const [submitError, setSubmitError] = useState(null);

  const activitiesQuery = useLeadActivitiesQuery(
    lead.id,
    {
      page,
      page_size: 20,
      activity_type: activityTypeFilter || undefined,
      sort_order: sortOrder,
    },
    { enabled: canReadActivities }
  );

  const createMutation = useCreateLeadActivityMutation();

  const formik = useFormik({
    initialValues: {
      activity_type: 'note',
      summary: '',
      details: '',
      occurred_at: '',
    },
    validationSchema: leadActivityValidationSchema,
    onSubmit: async (values, { resetForm }) => {
      setSubmitError(null);
      try {
        const created = await createMutation.mutateAsync({
          leadId: lead.id,
          payload: {
            activity_type: values.activity_type,
            summary: values.summary.trim(),
            details: values.details.trim() ? values.details.trim() : null,
            occurred_at: toUtcIsoOrNull(values.occurred_at),
          },
        });
        resetForm();
        setPage(1);
        onActivityAdded?.(created);
      } catch (error) {
        setSubmitError(extractApiErrorMessage(error, 'Unable to log activity.'));
      }
    },
  });

  const resolveActorName = (actorId) => {
    if (!actorId) {
      return 'System';
    }
    const matched = userMap?.get(actorId);
    if (matched) {
      return matched.full_name;
    }
    if (user?.id === actorId) {
      return user.full_name;
    }
    return `User ${formatShortId(actorId)}`;
  };

  if (!canReadActivities) {
    return (
      <SectionCard title="Activity Timeline">
        <Alert severity="info">
          You do not have permission (`lead_activities:read`) to view lead activities.
        </Alert>
      </SectionCard>
    );
  }

  const activities = activitiesQuery.data?.items || [];
  const totalPages = activitiesQuery.data?.total_pages || 0;
  const totalCount = activitiesQuery.data?.total || 0;

  return (
    <SectionCard
      title="Activity Timeline"
      subtitle={`Append-only audit and interaction history (${totalCount} ${
        totalCount === 1 ? 'entry' : 'entries'
      }).`}
      action={
        <Stack direction="row" spacing={1.25} flexWrap="wrap">
          <FormControl size="small" sx={{ minWidth: 165 }}>
            <InputLabel id="activity-type-filter-label">Filter Type</InputLabel>
            <Select
              labelId="activity-type-filter-label"
              label="Filter Type"
              value={activityTypeFilter}
              onChange={(e) => {
                setActivityTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <MenuItem value="">All types</MenuItem>
              {ALL_ACTIVITY_TYPE_OPTIONS.map((option) => (
                <MenuItem key={option.value} value={option.value}>
                  {option.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <FormControl size="small" sx={{ minWidth: 140 }}>
            <InputLabel id="activity-sort-order-label">Order</InputLabel>
            <Select
              labelId="activity-sort-order-label"
              label="Order"
              value={sortOrder}
              onChange={(e) => {
                setSortOrder(e.target.value);
                setPage(1);
              }}
            >
              <MenuItem value="desc">Newest first</MenuItem>
              <MenuItem value="asc">Oldest first</MenuItem>
            </Select>
          </FormControl>
        </Stack>
      }
    >
      <Stack spacing={3}>
        {canCreateActivity && !lead.is_archived && (
          <Box
            component="form"
            onSubmit={formik.handleSubmit}
            noValidate
            sx={{
              p: 2,
              borderRadius: 2,
              bgcolor: brandColors.workspaceBg,
              border: `1px solid ${brandColors.borderSubtle}`,
            }}
          >
            <Stack spacing={2}>
              <Stack direction="row" alignItems="center" spacing={1}>
                <AddCommentOutlinedIcon fontSize="small" color="primary" />
                <Typography variant="subtitle2" fontWeight={700}>
                  Log New Activity
                </Typography>
              </Stack>

              {submitError && (
                <Alert severity="error" role="alert">
                  {submitError}
                </Alert>
              )}

              <Grid container spacing={2}>
                <Grid size={{ xs: 12, sm: 4 }}>
                  <FormControl fullWidth size="small" disabled={createMutation.isPending}>
                    <InputLabel id="new-activity-type-label">Activity Type</InputLabel>
                    <Select
                      labelId="new-activity-type-label"
                      id="new-activity-type"
                      name="activity_type"
                      label="Activity Type"
                      value={formik.values.activity_type}
                      onChange={formik.handleChange}
                    >
                      {MANUAL_ACTIVITY_TYPE_OPTIONS.map((option) => (
                        <MenuItem key={option.value} value={option.value}>
                          {option.label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>

                <Grid size={{ xs: 12, sm: 8 }}>
                  <TextField
                    id="new-activity-summary"
                    name="summary"
                    label="Summary"
                    size="small"
                    required
                    fullWidth
                    placeholder="e.g. Discovery call completed with CTO"
                    value={formik.values.summary}
                    onChange={formik.handleChange}
                    onBlur={formik.handleBlur}
                    error={formik.touched.summary && Boolean(formik.errors.summary)}
                    helperText={formik.touched.summary && formik.errors.summary}
                    disabled={createMutation.isPending}
                  />
                </Grid>

                <Grid size={{ xs: 12, sm: 8 }}>
                  <TextField
                    id="new-activity-details"
                    name="details"
                    label="Details (Optional)"
                    size="small"
                    fullWidth
                    multiline
                    minRows={2}
                    placeholder="Add call notes, next steps, or client feedback..."
                    value={formik.values.details}
                    onChange={formik.handleChange}
                    disabled={createMutation.isPending}
                  />
                </Grid>

                <Grid size={{ xs: 12, sm: 4 }}>
                  <TextField
                    id="new-activity-occurred-at"
                    name="occurred_at"
                    label="Occurred At (Optional)"
                    type="datetime-local"
                    size="small"
                    fullWidth
                    slotProps={{ inputLabel: { shrink: true } }}
                    value={formik.values.occurred_at}
                    onChange={formik.handleChange}
                    onBlur={formik.handleBlur}
                    error={
                      formik.touched.occurred_at && Boolean(formik.errors.occurred_at)
                    }
                    helperText={formik.touched.occurred_at && formik.errors.occurred_at}
                    disabled={createMutation.isPending}
                  />
                </Grid>
              </Grid>

              <Box display="flex" justifyContent="flex-end">
                <Button
                  type="submit"
                  variant="contained"
                  size="small"
                  disabled={createMutation.isPending}
                  startIcon={
                    createMutation.isPending ? (
                      <CircularProgress size={14} color="inherit" />
                    ) : null
                  }
                >
                  {createMutation.isPending ? 'Logging...' : 'Log Activity'}
                </Button>
              </Box>
            </Stack>
          </Box>
        )}

        {lead.is_archived && canCreateActivity && (
          <Alert severity="info">
            This lead is archived. Existing activity history remains read-only, and new
            activities cannot be added.
          </Alert>
        )}

        <Divider />

        {activitiesQuery.isLoading ? (
          <LoadingState message="Loading activity timeline..." />
        ) : activitiesQuery.isError ? (
          <ErrorState
            title="Unable to load activities"
            message={extractApiErrorMessage(activitiesQuery.error)}
            onRetry={() => activitiesQuery.refetch()}
          />
        ) : activities.length === 0 ? (
          <EmptyState
            compact
            icon={TimelineOutlinedIcon}
            title="No activities recorded"
            description={
              activityTypeFilter
                ? 'No activity records match the selected activity type filter.'
                : 'No activity entries have been recorded on this lead yet.'
            }
          />
        ) : (
          <Stack spacing={1.75}>
            {activities.map((activity) => {
              const Icon = getActivityIcon(activity.activity_type);
              return (
                <Box
                  key={activity.id}
                  sx={{
                    p: 2,
                    borderRadius: 1.5,
                    border: `1px solid ${brandColors.borderSubtle}`,
                    bgcolor: '#FFFFFF',
                  }}
                >
                  <Stack
                    direction={{ xs: 'column', sm: 'row' }}
                    justifyContent="space-between"
                    alignItems={{ xs: 'flex-start', sm: 'center' }}
                    spacing={1}
                  >
                    <Stack direction="row" spacing={1.25} alignItems="center">
                      <Box
                        sx={{
                          width: 30,
                          height: 30,
                          borderRadius: '50%',
                          bgcolor: brandColors.lightLavender,
                          color: brandColors.deepPlum,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          flexShrink: 0,
                        }}
                      >
                        <Icon sx={{ fontSize: 16 }} />
                      </Box>
                      <Box>
                        <Typography variant="subtitle2" fontWeight={700}>
                          {activity.summary}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          {resolveActorName(activity.actor_id)} ·{' '}
                          {formatDateTime(activity.occurred_at)}
                        </Typography>
                      </Box>
                    </Stack>

                    <Chip
                      label={formatActivityTypeLabel(activity.activity_type)}
                      size="small"
                      sx={{
                        bgcolor: brandColors.workspaceBg,
                        border: `1px solid ${brandColors.borderSubtle}`,
                        color: brandColors.textSecondary,
                      }}
                    />
                  </Stack>

                  {activity.details && (
                    <Typography
                      variant="body2"
                      color="text.secondary"
                      sx={{ mt: 1.25, pl: { sm: 5.25 }, whiteSpace: 'pre-line' }}
                    >
                      {activity.details}
                    </Typography>
                  )}
                </Box>
              );
            })}

            {totalPages > 1 && (
              <Box display="flex" justifyContent="flex-end" pt={1}>
                <Pagination
                  count={totalPages}
                  page={page}
                  onChange={(_, nextPage) => setPage(nextPage)}
                  color="primary"
                  size="small"
                />
              </Box>
            )}
          </Stack>
        )}
      </Stack>
    </SectionCard>
  );
}
