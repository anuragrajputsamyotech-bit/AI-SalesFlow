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
import { useArchiveContactMutation } from '../hooks/useContactsQueries';

export default function ContactArchiveDialog({ open, onClose, contact, onSuccess }) {
  const [submitError, setSubmitError] = useState(null);
  const archiveMutation = useArchiveContactMutation();
  const isSubmitting = archiveMutation.isPending;

  if (!contact) {
    return null;
  }

  const handleConfirmArchive = async () => {
    setSubmitError(null);
    try {
      const updated = await archiveMutation.mutateAsync(contact.id);
      onSuccess?.(updated, 'Contact archived successfully.');
      onClose();
    } catch (error) {
      setSubmitError(extractApiErrorMessage(error, 'Unable to archive contact.'));
    }
  };

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="xs"
      aria-labelledby="contact-archive-dialog-title"
    >
      <DialogTitle id="contact-archive-dialog-title" sx={{ fontWeight: 700 }}>
        Archive Contact
      </DialogTitle>

      <DialogContent dividers>
        <Stack spacing={1.5}>
          {submitError && (
            <Alert severity="error" role="alert">
              {submitError}
            </Alert>
          )}
          <Typography variant="body2" color="text.primary">
            Are you sure you want to archive <strong>{contact.full_name}</strong>?
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Archived contacts become read-only and are hidden from active directory
            selections while existing company and lead references remain preserved.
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
          {isSubmitting ? 'Archiving...' : 'Archive Contact'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
