import { useEffect, useMemo, useRef, useState } from 'react';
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
  FormControlLabel,
  FormHelperText,
  Grid2 as Grid,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Switch,
  TextField,
} from '@mui/material';
import { useFormik } from 'formik';

import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { formatShortId } from '../constants/contactConstants';
import {
  useCreateContactMutation,
  useUpdateContactMutation,
} from '../hooks/useContactsQueries';
import { contactValidationSchema } from '../schemas/contactSchemas';

function normalizeOptionalText(value) {
  if (value === null || value === undefined) {
    return null;
  }
  const trimmed = String(value).trim();
  return trimmed ? trimmed : null;
}

function normalizeOptionalEmail(value) {
  const cleaned = normalizeOptionalText(value);
  return cleaned ? cleaned.toLowerCase() : null;
}

export default function ContactFormDialog({
  open,
  onClose,
  contact = null,
  references,
  onSuccess,
}) {
  const isEditMode = Boolean(contact);
  const [submitError, setSubmitError] = useState(null);

  const createMutation = useCreateContactMutation();
  const updateMutation = useUpdateContactMutation();
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const {
    companies = [],
    companyMap = new Map(),
    canReadCompanies = false,
  } = references || {};

  const initialValues = useMemo(
    () => ({
      full_name: contact?.full_name || '',
      company_id: contact?.company_id || '',
      email: contact?.email || '',
      phone: contact?.phone || '',
      job_title: contact?.job_title || '',
      linkedin_url: contact?.linkedin_url || '',
      is_primary: Boolean(contact?.is_primary),
      notes: contact?.notes || '',
    }),
    [contact]
  );

  const formik = useFormik({
    enableReinitialize: true,
    initialValues,
    validationSchema: contactValidationSchema,
    onSubmit: async (values) => {
      setSubmitError(null);
      try {
        const companyId = values.company_id ? values.company_id.trim() : null;
        const normalizedNext = {
          full_name: values.full_name.trim(),
          company_id: companyId,
          email: normalizeOptionalEmail(values.email),
          phone: normalizeOptionalText(values.phone),
          job_title: normalizeOptionalText(values.job_title),
          linkedin_url: normalizeOptionalText(values.linkedin_url),
          is_primary: companyId ? Boolean(values.is_primary) : false,
          notes: normalizeOptionalText(values.notes),
        };

        if (isEditMode) {
          const normalizedInitial = {
            full_name: (contact.full_name || '').trim(),
            company_id: contact.company_id || null,
            email: normalizeOptionalEmail(contact.email),
            phone: normalizeOptionalText(contact.phone),
            job_title: normalizeOptionalText(contact.job_title),
            linkedin_url: normalizeOptionalText(contact.linkedin_url),
            is_primary: Boolean(contact.is_primary),
            notes: normalizeOptionalText(contact.notes),
          };

          const patchPayload = {};
          for (const key of Object.keys(normalizedNext)) {
            if (normalizedNext[key] !== normalizedInitial[key]) {
              patchPayload[key] = normalizedNext[key];
            }
          }

          if (Object.keys(patchPayload).length === 0) {
            onClose();
            return;
          }

          const updated = await updateMutation.mutateAsync({
            contactId: contact.id,
            payload: patchPayload,
          });
          onSuccess?.(updated, 'Contact updated successfully.');
          onClose();
          return;
        }

        const created = await createMutation.mutateAsync(normalizedNext);
        onSuccess?.(created, 'Contact created successfully.');
        onClose();
      } catch (error) {
        setSubmitError(
          extractApiErrorMessage(
            error,
            isEditMode ? 'Unable to update contact.' : 'Unable to create contact.'
          )
        );
      }
    },
  });

  const { resetForm } = formik;
  const prevOpenRef = useRef(false);

  useEffect(() => {
    if (open && !prevOpenRef.current) {
      setSubmitError(null);
      resetForm({ values: initialValues });
    }
    prevOpenRef.current = open;
  }, [open, initialValues, resetForm]);

  const handleCompanyChange = (event) => {
    const nextCompanyId = event.target.value;
    formik.setFieldValue('company_id', nextCompanyId);
    if (!nextCompanyId && formik.values.is_primary) {
      formik.setFieldValue('is_primary', false);
    }
  };

  const missingCompanyOption =
    formik.values.company_id && !companyMap.has(formik.values.company_id);

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="md"
      aria-labelledby="contact-form-dialog-title"
    >
      <DialogTitle id="contact-form-dialog-title" sx={{ fontWeight: 700 }}>
        {isEditMode ? 'Edit Contact Details' : 'Create New Contact'}
      </DialogTitle>

      <Box component="form" onSubmit={formik.handleSubmit} noValidate>
        <DialogContent dividers>
          <Stack spacing={2.25}>
            {submitError && (
              <Alert severity="error" role="alert">
                {submitError}
              </Alert>
            )}

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="contact-full-name"
                  name="full_name"
                  label="Full Name"
                  required
                  fullWidth
                  placeholder="e.g. Priya Sharma"
                  value={formik.values.full_name}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.full_name && Boolean(formik.errors.full_name)}
                  helperText={formik.touched.full_name && formik.errors.full_name}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="contact-job-title"
                  name="job_title"
                  label="Job Title"
                  fullWidth
                  placeholder="e.g. VP Engineering"
                  value={formik.values.job_title}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.job_title && Boolean(formik.errors.job_title)}
                  helperText={formik.touched.job_title && formik.errors.job_title}
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="contact-email"
                  name="email"
                  label="Work Email"
                  type="email"
                  fullWidth
                  placeholder="priya@acmecloud.io"
                  value={formik.values.email}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.email && Boolean(formik.errors.email)}
                  helperText={formik.touched.email && formik.errors.email}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="contact-phone"
                  name="phone"
                  label="Phone"
                  fullWidth
                  placeholder="+1 555 010 2030"
                  value={formik.values.phone}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.phone && Boolean(formik.errors.phone)}
                  helperText={formik.touched.phone && formik.errors.phone}
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            <Grid container spacing={2} alignItems="center">
              <Grid size={{ xs: 12, sm: 7 }}>
                <FormControl
                  fullWidth
                  error={formik.touched.company_id && Boolean(formik.errors.company_id)}
                  disabled={isSubmitting}
                >
                  <InputLabel id="contact-company-label">Company (Optional)</InputLabel>
                  <Select
                    labelId="contact-company-label"
                    id="contact-company"
                    name="company_id"
                    label="Company (Optional)"
                    value={formik.values.company_id}
                    onChange={handleCompanyChange}
                  >
                    <MenuItem value="">Standalone (No company linked)</MenuItem>
                    {missingCompanyOption && (
                      <MenuItem value={formik.values.company_id}>
                        Linked Company ({formatShortId(formik.values.company_id)})
                      </MenuItem>
                    )}
                    {companies.map((company) => (
                      <MenuItem key={company.id} value={company.id}>
                        {company.name}
                        {company.domain ? ` (${company.domain})` : ''}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {(formik.touched.company_id && formik.errors.company_id) ||
                      (!canReadCompanies
                        ? 'Company directory requires companies:read permission.'
                        : isEditMode
                          ? 'Reassigning companies is blocked if linked leads reference another company.'
                          : 'Optional organization association for this contact.')}
                  </FormHelperText>
                </FormControl>
              </Grid>

              <Grid size={{ xs: 12, sm: 5 }}>
                <FormControl
                  error={formik.touched.is_primary && Boolean(formik.errors.is_primary)}
                >
                  <FormControlLabel
                    control={
                      <Switch
                        id="contact-is-primary"
                        name="is_primary"
                        checked={Boolean(formik.values.is_primary)}
                        onChange={(e) =>
                          formik.setFieldValue('is_primary', e.target.checked)
                        }
                        disabled={isSubmitting || !formik.values.company_id}
                      />
                    }
                    label="Primary Company Contact"
                  />
                  <FormHelperText>
                    {(formik.touched.is_primary && formik.errors.is_primary) ||
                      (!formik.values.company_id
                        ? 'Select a company to enable primary status.'
                        : 'Only one active primary contact is allowed per company.')}
                  </FormHelperText>
                </FormControl>
              </Grid>
            </Grid>

            <TextField
              id="contact-linkedin"
              name="linkedin_url"
              label="LinkedIn Profile URL"
              fullWidth
              placeholder="https://www.linkedin.com/in/priya-sharma"
              value={formik.values.linkedin_url}
              onChange={formik.handleChange}
              onBlur={formik.handleBlur}
              error={formik.touched.linkedin_url && Boolean(formik.errors.linkedin_url)}
              helperText={formik.touched.linkedin_url && formik.errors.linkedin_url}
              disabled={isSubmitting}
            />

            <TextField
              id="contact-notes"
              name="notes"
              label="Notes"
              fullWidth
              multiline
              minRows={3}
              placeholder="Preferred communication channel, role in buying committee, or key context..."
              value={formik.values.notes}
              onChange={formik.handleChange}
              disabled={isSubmitting}
            />
          </Stack>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={isSubmitting} color="inherit">
            Cancel
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={isSubmitting}
            startIcon={isSubmitting ? <CircularProgress size={16} color="inherit" /> : null}
          >
            {isSubmitting
              ? isEditMode
                ? 'Saving...'
                : 'Creating...'
              : isEditMode
                ? 'Save Changes'
                : 'Create Contact'}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
