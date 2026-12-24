import { useState } from 'react';
import {
  Alert,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  Typography,
} from '@mui/material';

import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { useArchiveLeadMutation } from '../hooks/useLeadsQueries';

export default function LeadArchiveDialog({ open, onClose, lead, onSuccess }) {
  const [submitError, setSubmitError] = useState(null);
  const archiveMutation = useArchiveLeadMutation();
  const isSubmitting = archiveMutation.isPending;

  if (!lead) {
    return null;
  }

  const handleConfirmArchive = async () => {
    setSubmitError(null);
    try {
      const updated = await archiveMutation.mutateAsync(lead.id);
      onSuccess?.(updated, 'Lead archived successfully.');
      onClose();
    } catch (error) {
      setSubmitError(extractApiErrorMessage(error, 'Unable to archive lead.'));
    }
  };

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="xs"
      aria-labelledby="lead-archive-dialog-title"
    >
      <DialogTitle id="lead-archive-dialog-title" sx={{ fontWeight: 700 }}>
        Archive Lead
      </DialogTitle>

      <DialogContent dividers>
        <Stack spacing={1.5}>
          {submitError && (
            <Alert severity="error" role="alert">
              {submitError}
            </Alert>
          )}
          <Typography variant="body2" color="text.primary">
            Are you sure you want to archive <strong>{lead.title}</strong>?
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Archived leads become read-only and are hidden from the default active
            pipeline view, while their activity audit history is preserved.
          </Typography>
        </Stack>
      </DialogContent>

      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button onClick={onClose} disabled={isSubmitting} color="inherit">
          Cancel
        </Button>
        <Button
          variant="contained"
          color="error"
          onClick={handleConfirmArchive}
          disabled={isSubmitting}
          startIcon={isSubmitting ? <CircularProgress size={16} color="inherit" /> : null}
        >
          {isSubmitting ? 'Archiving...' : 'Archive Lead'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
