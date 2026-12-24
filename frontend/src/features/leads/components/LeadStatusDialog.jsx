import { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormHelperText,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { useFormik } from 'formik';

import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import {
  CLOSE_REASON_REQUIRED_STATUSES,
  getAllowedNextStatuses,
  LEAD_STATUS_META,
  REOPENABLE_CLOSED_STATUSES,
  TERMINAL_CLOSED_STATUSES,
} from '../constants/leadConstants';
import { useTransitionLeadStatusMutation } from '../hooks/useLeadsQueries';
import { leadStatusValidationSchema } from '../schemas/leadSchemas';
import LeadStatusChip from './LeadStatusChip';

export default function LeadStatusDialog({ open, onClose, lead, onSuccess }) {
  const [submitError, setSubmitError] = useState(null);
  const transitionMutation = useTransitionLeadStatusMutation();
  const isSubmitting = transitionMutation.isPending;

  const allowedTargets = useMemo(
    () => (lead ? getAllowedNextStatuses(lead.status) : []),
    [lead]
  );
  const isTerminal = Boolean(lead && TERMINAL_CLOSED_STATUSES.has(lead.status));
  const isReopenable = Boolean(lead && REOPENABLE_CLOSED_STATUSES.has(lead.status));

  const formik = useFormik({
    enableReinitialize: true,
    initialValues: {
      status: allowedTargets[0] || '',
      close_reason: '',
    },
    validationSchema: leadStatusValidationSchema,
    onSubmit: async (values) => {
      if (!lead || !values.status) {
        return;
      }
      setSubmitError(null);
      try {
        const updated = await transitionMutation.mutateAsync({
          leadId: lead.id,
          status: values.status,
          close_reason: CLOSE_REASON_REQUIRED_STATUSES.has(values.status)
            ? values.close_reason.trim()
            : null,
        });
        onSuccess?.(
          updated,
          `Status updated to ${LEAD_STATUS_META[updated.status]?.label || updated.status}.`
        );
        onClose();
      } catch (error) {
        setSubmitError(
          extractApiErrorMessage(error, 'Unable to transition lead status.')
        );
      }
    },
  });

  useEffect(() => {
    if (open) {
      setSubmitError(null);
    }
  }, [open]);

  if (!lead) {
    return null;
  }

  const requiresCloseReason = CLOSE_REASON_REQUIRED_STATUSES.has(formik.values.status);

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="sm"
      aria-labelledby="lead-status-dialog-title"
    >
      <DialogTitle id="lead-status-dialog-title" sx={{ fontWeight: 700 }}>
        Update Lead Status
      </DialogTitle>

      <Box component="form" onSubmit={formik.handleSubmit} noValidate>
        <DialogContent dividers>
          <Stack spacing={2.25}>
            {submitError && (
              <Alert severity="error" role="alert">
                {submitError}
              </Alert>
            )}

            <Stack direction="row" alignItems="center" spacing={1.25}>
              <Typography variant="body2" color="text.secondary">
                Current status:
              </Typography>
              <LeadStatusChip status={lead.status} />
            </Stack>

            {lead.is_archived ? (
              <Alert severity="warning">
                Archived leads cannot change status.
              </Alert>
            ) : isTerminal ? (
              <Alert severity="info">
                <strong>Won</strong> is a terminal pipeline status. No further status
                transitions are permitted.
              </Alert>
            ) : (
              <>
                {isReopenable && (
                  <Alert severity="info">
                    Closed leads marked <strong>Lost</strong> or{' '}
                    <strong>Disqualified</strong> can only be reopened to{' '}
                    <strong>Researching</strong> or <strong>Qualified</strong>.
                  </Alert>
                )}

                <FormControl
                  fullWidth
                  required
                  error={formik.touched.status && Boolean(formik.errors.status)}
                  disabled={isSubmitting}
                >
                  <InputLabel id="transition-target-status-label">
                    Next Pipeline Status
                  </InputLabel>
                  <Select
                    labelId="transition-target-status-label"
                    id="transition-target-status"
                    name="status"
                    label="Next Pipeline Status"
                    value={
                      allowedTargets.includes(formik.values.status)
                        ? formik.values.status
                        : ''
                    }
                    onChange={(e) => {
                      formik.handleChange(e);
                      if (!CLOSE_REASON_REQUIRED_STATUSES.has(e.target.value)) {
                        formik.setFieldValue('close_reason', '');
                      }
                    }}
                  >
                    {allowedTargets.map((statusKey) => (
                      <MenuItem key={statusKey} value={statusKey}>
                        {LEAD_STATUS_META[statusKey]?.label || statusKey}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {(formik.touched.status && formik.errors.status) ||
                      'Available options follow the backend workflow transition matrix.'}
                  </FormHelperText>
                </FormControl>

                {requiresCloseReason && (
                  <TextField
                    id="transition-close-reason"
                    name="close_reason"
                    label="Close Reason"
                    required
                    fullWidth
                    multiline
                    minRows={2}
                    placeholder="Provide a clear reason for marking this lead lost or disqualified..."
                    value={formik.values.close_reason}
                    onChange={formik.handleChange}
                    onBlur={formik.handleBlur}
                    error={
                      formik.touched.close_reason && Boolean(formik.errors.close_reason)
                    }
                    helperText={
                      formik.touched.close_reason && formik.errors.close_reason
                    }
                    disabled={isSubmitting}
                  />
                )}
              </>
            )}
          </Stack>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={isSubmitting} color="inherit">
            Cancel
          </Button>
          {!lead.is_archived && !isTerminal && (
            <Button
              type="submit"
              variant="contained"
              disabled={isSubmitting || allowedTargets.length === 0}
              startIcon={
                isSubmitting ? <CircularProgress size={16} color="inherit" /> : null
              }
            >
              {isSubmitting ? 'Updating...' : 'Confirm Transition'}
            </Button>
          )}
        </DialogActions>
      </Box>
    </Dialog>
  );
}
