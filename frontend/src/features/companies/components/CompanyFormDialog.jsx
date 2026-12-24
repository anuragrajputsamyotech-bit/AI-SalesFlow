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
  FormHelperText,
  Grid2 as Grid,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
} from '@mui/material';
import { useFormik } from 'formik';

import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { COMPANY_SIZE_OPTIONS } from '../constants/companyConstants';
import {
  useCreateCompanyMutation,
  useUpdateCompanyMutation,
} from '../hooks/useCompaniesQueries';
import { companyValidationSchema } from '../schemas/companySchemas';

function normalizeOptionalText(value) {
  if (value === null || value === undefined) {
    return null;
  }
  const trimmed = String(value).trim();
  return trimmed ? trimmed : null;
}

function normalizeOptionalDomain(value) {
  const cleaned = normalizeOptionalText(value);
  return cleaned ? cleaned.toLowerCase() : null;
}

export default function CompanyFormDialog({
  open,
  onClose,
  company = null,
  onSuccess,
}) {
  const isEditMode = Boolean(company);
  const [submitError, setSubmitError] = useState(null);

  const createMutation = useCreateCompanyMutation();
  const updateMutation = useUpdateCompanyMutation();
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const initialValues = useMemo(
    () => ({
      name: company?.name || '',
      website: company?.website || '',
      domain: company?.domain || '',
      industry: company?.industry || '',
      company_size: company?.company_size || '',
      country: company?.country || '',
      city: company?.city || '',
      linkedin_url: company?.linkedin_url || '',
      description: company?.description || '',
    }),
    [company]
  );

  const formik = useFormik({
    enableReinitialize: true,
    initialValues,
    validationSchema: companyValidationSchema,
    onSubmit: async (values) => {
      setSubmitError(null);
      try {
        const normalizedNext = {
          name: values.name.trim(),
          website: normalizeOptionalText(values.website),
          domain: normalizeOptionalDomain(values.domain),
          industry: normalizeOptionalText(values.industry),
          company_size: values.company_size || null,
          country: normalizeOptionalText(values.country),
          city: normalizeOptionalText(values.city),
          linkedin_url: normalizeOptionalText(values.linkedin_url),
          description: normalizeOptionalText(values.description),
        };

        if (isEditMode) {
          const normalizedInitial = {
            name: (company.name || '').trim(),
            website: normalizeOptionalText(company.website),
            domain: normalizeOptionalDomain(company.domain),
            industry: normalizeOptionalText(company.industry),
            company_size: company.company_size || null,
            country: normalizeOptionalText(company.country),
            city: normalizeOptionalText(company.city),
            linkedin_url: normalizeOptionalText(company.linkedin_url),
            description: normalizeOptionalText(company.description),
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
            companyId: company.id,
            payload: patchPayload,
          });
          onSuccess?.(updated, 'Company updated successfully.');
          onClose();
          return;
        }

        const created = await createMutation.mutateAsync(normalizedNext);
        onSuccess?.(created, 'Company created successfully.');
        onClose();
      } catch (error) {
        setSubmitError(
          extractApiErrorMessage(
            error,
            isEditMode ? 'Unable to update company.' : 'Unable to create company.'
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

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="md"
      aria-labelledby="company-form-dialog-title"
    >
      <DialogTitle id="company-form-dialog-title" sx={{ fontWeight: 700 }}>
        {isEditMode ? 'Edit Company Details' : 'Create New Company'}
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
              <Grid size={{ xs: 12, sm: 7 }}>
                <TextField
                  id="company-name"
                  name="name"
                  label="Company Name"
                  required
                  fullWidth
                  placeholder="e.g. Acme Cloud Corp"
                  value={formik.values.name}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.name && Boolean(formik.errors.name)}
                  helperText={formik.touched.name && formik.errors.name}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 5 }}>
                <TextField
                  id="company-domain"
                  name="domain"
                  label="Domain"
                  fullWidth
                  placeholder="e.g. acmecloud.io"
                  value={formik.values.domain}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.domain && Boolean(formik.errors.domain)}
                  helperText={
                    (formik.touched.domain && formik.errors.domain) ||
                    'Lowercase bare domain (unique across active companies).'
                  }
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="company-website"
                  name="website"
                  label="Website URL"
                  fullWidth
                  placeholder="https://acmecloud.io"
                  value={formik.values.website}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.website && Boolean(formik.errors.website)}
                  helperText={formik.touched.website && formik.errors.website}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 6 }}>
                <TextField
                  id="company-linkedin"
                  name="linkedin_url"
                  label="LinkedIn URL"
                  fullWidth
                  placeholder="https://www.linkedin.com/company/acme"
                  value={formik.values.linkedin_url}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={
                    formik.touched.linkedin_url && Boolean(formik.errors.linkedin_url)
                  }
                  helperText={formik.touched.linkedin_url && formik.errors.linkedin_url}
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 4 }}>
                <TextField
                  id="company-industry"
                  name="industry"
                  label="Industry"
                  fullWidth
                  placeholder="e.g. FinTech SaaS"
                  value={formik.values.industry}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.industry && Boolean(formik.errors.industry)}
                  helperText={formik.touched.industry && formik.errors.industry}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 3 }}>
                <FormControl
                  fullWidth
                  error={
                    formik.touched.company_size && Boolean(formik.errors.company_size)
                  }
                  disabled={isSubmitting}
                >
                  <InputLabel id="company-size-label">Company Size</InputLabel>
                  <Select
                    labelId="company-size-label"
                    id="company-size"
                    name="company_size"
                    label="Company Size"
                    value={formik.values.company_size}
                    onChange={formik.handleChange}
                  >
                    <MenuItem value="">Not specified</MenuItem>
                    {COMPANY_SIZE_OPTIONS.map((option) => (
                      <MenuItem key={option.value} value={option.value}>
                        {option.label}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {formik.touched.company_size && formik.errors.company_size}
                  </FormHelperText>
                </FormControl>
              </Grid>

              <Grid size={{ xs: 12, sm: 2.5 }}>
                <TextField
                  id="company-city"
                  name="city"
                  label="City"
                  fullWidth
                  value={formik.values.city}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.city && Boolean(formik.errors.city)}
                  helperText={formik.touched.city && formik.errors.city}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 2.5 }}>
                <TextField
                  id="company-country"
                  name="country"
                  label="Country"
                  fullWidth
                  value={formik.values.country}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={formik.touched.country && Boolean(formik.errors.country)}
                  helperText={formik.touched.country && formik.errors.country}
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            <TextField
              id="company-description"
              name="description"
              label="Description"
              fullWidth
              multiline
              minRows={3}
              placeholder="Overview of products, tech stack, or account context..."
              value={formik.values.description}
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
                : 'Create Company'}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
