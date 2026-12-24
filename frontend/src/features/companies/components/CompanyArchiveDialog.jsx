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
import { useArchiveCompanyMutation } from '../hooks/useCompaniesQueries';

export default function CompanyArchiveDialog({ open, onClose, company, onSuccess }) {
  const [submitError, setSubmitError] = useState(null);
  const archiveMutation = useArchiveCompanyMutation();
  const isSubmitting = archiveMutation.isPending;

  if (!company) {
    return null;
  }

  const handleConfirmArchive = async () => {
    setSubmitError(null);
    try {
      const updated = await archiveMutation.mutateAsync(company.id);
      onSuccess?.(updated, 'Company archived successfully.');
      onClose();
    } catch (error) {
      setSubmitError(extractApiErrorMessage(error, 'Unable to archive company.'));
    }
  };

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="xs"
      aria-labelledby="company-archive-dialog-title"
    >
      <DialogTitle id="company-archive-dialog-title" sx={{ fontWeight: 700 }}>
        Archive Company
      </DialogTitle>

      <DialogContent dividers>
        <Stack spacing={1.5}>
          {submitError && (
            <Alert severity="error" role="alert">
              {submitError}
            </Alert>
          )}
          <Typography variant="body2" color="text.primary">
            Are you sure you want to archive <strong>{company.name}</strong>?
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Archived companies cannot be updated or linked to new contacts or leads, while
            existing linked records remain preserved.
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
          {isSubmitting ? 'Archiving...' : 'Archive Company'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
