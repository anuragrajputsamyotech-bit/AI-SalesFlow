import { useEffect, useState } from 'react';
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
import { useAuth } from '../../auth/hooks/useAuth';
import { formatShortId } from '../constants/leadConstants';
import { useAssignLeadMutation } from '../hooks/useLeadsQueries';
import { leadAssignValidationSchema } from '../schemas/leadSchemas';

export default function LeadAssignDialog({
  open,
  onClose,
  lead,
  references,
  onSuccess,
}) {
  const { user } = useAuth();
  const [submitError, setSubmitError] = useState(null);
  const assignMutation = useAssignLeadMutation();
  const isSubmitting = assignMutation.isPending;

  const {
    eligibleAssignees = [],
    userMap = new Map(),
    canReadUsers = false,
  } = references || {};

  const currentAssignee = lead?.assigned_to_id ? userMap.get(lead.assigned_to_id) : null;
  const currentAssigneeLabel = lead?.assigned_to_id
    ? currentAssignee
      ? `${currentAssignee.full_name} (${currentAssignee.email})`
      : `User ${formatShortId(lead.assigned_to_id)}`
    : 'Unassigned';

  const formik = useFormik({
    enableReinitialize: true,
    initialValues: {
      assigned_to_id: lead?.assigned_to_id || '',
    },
    validationSchema: leadAssignValidationSchema,
    onSubmit: async (values) => {
      if (!lead) {
        return;
      }
      setSubmitError(null);
      const nextAssigneeId = values.assigned_to_id ? values.assigned_to_id.trim() : null;
      try {
        const updated = await assignMutation.mutateAsync({
          leadId: lead.id,
          assigned_to_id: nextAssigneeId,
        });
        onSuccess?.(
          updated,
          nextAssigneeId ? 'Lead owner updated.' : 'Lead unassigned.'
        );
        onClose();
      } catch (error) {
        setSubmitError(extractApiErrorMessage(error, 'Unable to update lead assignee.'));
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

  const missingSelectedUser =
    formik.values.assigned_to_id &&
    !eligibleAssignees.some((u) => u.id === formik.values.assigned_to_id);

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="sm"
      aria-labelledby="lead-assign-dialog-title"
    >
      <DialogTitle id="lead-assign-dialog-title" sx={{ fontWeight: 700 }}>
        Assign Lead Owner
      </DialogTitle>

      <Box component="form" onSubmit={formik.handleSubmit} noValidate>
        <DialogContent dividers>
          <Stack spacing={2.25}>
            {submitError && (
              <Alert severity="error" role="alert">
                {submitError}
              </Alert>
            )}

            <Box
              sx={{
                p: 1.5,
                borderRadius: 1.5,
                bgcolor: 'background.default',
                border: '1px solid',
                borderColor: 'divider',
              }}
            >
              <Typography variant="caption" color="text.secondary" display="block">
                Current Assignee
              </Typography>
              <Typography variant="body2" fontWeight={600} color="text.primary">
                {currentAssigneeLabel}
              </Typography>
            </Box>

            {lead.is_archived ? (
              <Alert severity="warning">Archived leads cannot be assigned.</Alert>
            ) : canReadUsers ? (
              <FormControl
                fullWidth
                error={
                  formik.touched.assigned_to_id && Boolean(formik.errors.assigned_to_id)
                }
                disabled={isSubmitting}
              >
                <InputLabel id="assign-user-select-label">Select Lead Owner</InputLabel>
                <Select
                  labelId="assign-user-select-label"
                  id="assign-user-select"
                  name="assigned_to_id"
                  label="Select Lead Owner"
                  value={formik.values.assigned_to_id}
                  onChange={formik.handleChange}
                >
                  <MenuItem value="">Unassigned</MenuItem>
                  {missingSelectedUser && (
                    <MenuItem value={formik.values.assigned_to_id}>
                      {currentAssigneeLabel}
                    </MenuItem>
                  )}
                  {eligibleAssignees.map((account) => (
                    <MenuItem key={account.id} value={account.id}>
                      {account.full_name} ({account.email})
                    </MenuItem>
                  ))}
                </Select>
                <FormHelperText>
                  {(formik.touched.assigned_to_id && formik.errors.assigned_to_id) ||
                    'Only active users with lead-handling permissions are listed.'}
                </FormHelperText>
              </FormControl>
            ) : (
              <Stack spacing={1.5}>
                <Alert severity="info">
                  Employee directory lookup requires Administrator (`users:read`) access.
                  You can assign the lead to yourself, unassign it, or provide an eligible
                  user UUID.
                </Alert>

                <Stack direction="row" spacing={1}>
                  {user?.id && (
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() => formik.setFieldValue('assigned_to_id', user.id)}
                      disabled={isSubmitting}
                    >
                      Assign to me
                    </Button>
                  )}
                  <Button
                    size="small"
                    variant="outlined"
                    color="inherit"
                    onClick={() => formik.setFieldValue('assigned_to_id', '')}
                    disabled={isSubmitting}
                  >
                    Unassign
                  </Button>
                </Stack>

                <TextField
                  id="assign-user-uuid"
                  name="assigned_to_id"
                  label="Assignee User UUID (blank to unassign)"
                  fullWidth
                  placeholder="Leave blank to unassign or paste user UUID..."
                  value={formik.values.assigned_to_id}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={
                    formik.touched.assigned_to_id &&
                    Boolean(formik.errors.assigned_to_id)
                  }
                  helperText={
                    formik.touched.assigned_to_id && formik.errors.assigned_to_id
                  }
                  disabled={isSubmitting}
                />
              </Stack>
            )}
          </Stack>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={isSubmitting} color="inherit">
            Cancel
          </Button>
          {!lead.is_archived && (
            <Button
              type="submit"
              variant="contained"
              disabled={isSubmitting}
              startIcon={
                isSubmitting ? <CircularProgress size={16} color="inherit" /> : null
              }
            >
              {isSubmitting ? 'Saving...' : 'Save Assignee'}
            </Button>
          )}
        </DialogActions>
      </Box>
    </Dialog>
  );
}
