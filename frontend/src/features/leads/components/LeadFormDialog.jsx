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
  Grid2 as Grid,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { useFormik } from 'formik';

import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import {
  CLOSE_REASON_REQUIRED_STATUSES,
  CLOSED_STATUSES,
  formatShortId,
  getAllowedNextStatuses,
  LEAD_PRIORITY_OPTIONS,
  LEAD_SOURCE_OPTIONS,
  LEAD_STATUSES,
  LEAD_STATUS_META,
  toDatetimeLocalValue,
  toUtcIsoOrNull,
} from '../constants/leadConstants';
import { useCreateLeadMutation, useUpdateLeadMutation } from '../hooks/useLeadsQueries';
import {
  leadCreateValidationSchema,
  leadEditValidationSchema,
} from '../schemas/leadSchemas';

function normalizeOptionalText(val) {
  if (val === null || val === undefined) {
    return null;
  }
  const trimmed = String(val).trim();
  return trimmed ? trimmed : null;
}

export default function LeadFormDialog({
  open,
  onClose,
  lead = null,
  references,
  onSuccess,
}) {
  const isEditMode = Boolean(lead);
  const { user, can } = useAuth();
  const [submitError, setSubmitError] = useState(null);

  const createMutation = useCreateLeadMutation();
  const updateMutation = useUpdateLeadMutation();
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const canAssignOthers = can(PERMISSIONS.LEADS_ASSIGN);
  const canTransitionStatus = can(PERMISSIONS.LEADS_TRANSITION_STATUS);

  const {
    companies = [],
    contacts = [],
    eligibleAssignees = [],
    companyMap = new Map(),
    contactMap = new Map(),
    canReadCompanies = false,
    canReadContacts = false,
    canReadUsers = false,
  } = references || {};

  const initialStatusOptions = useMemo(() => {
    const allowedFromNew = canTransitionStatus
      ? [LEAD_STATUSES.NEW, ...getAllowedNextStatuses(LEAD_STATUSES.NEW)]
      : [LEAD_STATUSES.NEW];
    return allowedFromNew.map((value) => ({
      value,
      label: LEAD_STATUS_META[value]?.label || value,
    }));
  }, [canTransitionStatus]);

  const initialValues = useMemo(() => {
    if (lead) {
      return {
        title: lead.title || '',
        description: lead.description || '',
        company_id: lead.company_id || '',
        primary_contact_id: lead.primary_contact_id || '',
        status: lead.status || LEAD_STATUSES.NEW,
        priority: lead.priority || 'medium',
        source: lead.source || 'other',
        estimated_budget:
          lead.estimated_budget !== null && lead.estimated_budget !== undefined
            ? String(lead.estimated_budget)
            : '',
        currency: lead.currency || 'USD',
        assigned_to_id: lead.assigned_to_id || '',
        next_follow_up_at: toDatetimeLocalValue(lead.next_follow_up_at),
        close_reason: '',
      };
    }

    return {
      title: '',
      description: '',
      company_id: '',
      primary_contact_id: '',
      status: LEAD_STATUSES.NEW,
      priority: 'medium',
      source: 'other',
      estimated_budget: '',
      currency: 'USD',
      assigned_to_id: '',
      next_follow_up_at: '',
      close_reason: '',
    };
  }, [lead]);

  const formik = useFormik({
    enableReinitialize: true,
    initialValues,
    validationSchema: isEditMode ? leadEditValidationSchema : leadCreateValidationSchema,
    onSubmit: async (values) => {
      setSubmitError(null);
      try {
        if (isEditMode) {
          const normalizedNext = {
            title: values.title.trim(),
            description: normalizeOptionalText(values.description),
            company_id: values.company_id || null,
            primary_contact_id: values.primary_contact_id || null,
            priority: values.priority,
            source: values.source,
            estimated_budget: values.estimated_budget.trim()
              ? Number(values.estimated_budget.trim()).toFixed(2)
              : null,
            currency: values.currency.trim().toUpperCase(),
            next_follow_up_at: toUtcIsoOrNull(values.next_follow_up_at),
          };

          const normalizedInitial = {
            title: (lead.title || '').trim(),
            description: normalizeOptionalText(lead.description),
            company_id: lead.company_id || null,
            primary_contact_id: lead.primary_contact_id || null,
            priority: lead.priority || 'medium',
            source: lead.source || 'other',
            estimated_budget:
              lead.estimated_budget !== null && lead.estimated_budget !== undefined
                ? Number(lead.estimated_budget).toFixed(2)
                : null,
            currency: (lead.currency || 'USD').toUpperCase(),
            next_follow_up_at: lead.next_follow_up_at
              ? toUtcIsoOrNull(toDatetimeLocalValue(lead.next_follow_up_at))
              : null,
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
            leadId: lead.id,
            payload: patchPayload,
          });
          onSuccess?.(updated, 'Lead updated successfully.');
          onClose();
          return;
        }

        const createPayload = {
          title: values.title.trim(),
          description: normalizeOptionalText(values.description),
          company_id: values.company_id || null,
          primary_contact_id: values.primary_contact_id || null,
          status: values.status,
          priority: values.priority,
          source: values.source,
          estimated_budget: values.estimated_budget.trim()
            ? Number(values.estimated_budget.trim()).toFixed(2)
            : null,
          currency: values.currency.trim().toUpperCase(),
          assigned_to_id: values.assigned_to_id ? values.assigned_to_id.trim() : null,
          next_follow_up_at: toUtcIsoOrNull(values.next_follow_up_at),
          close_reason: CLOSED_STATUSES.has(values.status)
            ? normalizeOptionalText(values.close_reason)
            : null,
        };

        const created = await createMutation.mutateAsync(createPayload);
        onSuccess?.(created, 'Lead created successfully.');
        onClose();
      } catch (error) {
        setSubmitError(
          extractApiErrorMessage(
            error,
            isEditMode ? 'Unable to update lead.' : 'Unable to create lead.'
          )
        );
      }
    },
  });

  useEffect(() => {
    if (open) {
      setSubmitError(null);
    }
  }, [open]);

  const filteredContacts = useMemo(() => {
    if (!formik.values.company_id) {
      return contacts;
    }
    return contacts.filter(
      (contact) =>
        contact.company_id === formik.values.company_id || contact.company_id === null
    );
  }, [contacts, formik.values.company_id]);

  const handleCompanyChange = (event) => {
    const nextCompanyId = event.target.value;
    formik.setFieldValue('company_id', nextCompanyId);

    const selectedContact = contactMap.get(formik.values.primary_contact_id);
    if (
      nextCompanyId &&
      selectedContact?.company_id &&
      selectedContact.company_id !== nextCompanyId
    ) {
      formik.setFieldValue('primary_contact_id', '');
    }
  };

  const handleContactChange = (event) => {
    const nextContactId = event.target.value;
    formik.setFieldValue('primary_contact_id', nextContactId);
    const contact = contactMap.get(nextContactId);
    if (contact?.company_id) {
      formik.setFieldValue('company_id', contact.company_id);
    }
  };

  const showCloseReason =
    !isEditMode && CLOSE_REASON_REQUIRED_STATUSES.has(formik.values.status);

  const missingCompanyOption =
    formik.values.company_id && !companyMap.has(formik.values.company_id);
  const missingContactOption =
    formik.values.primary_contact_id && !contactMap.has(formik.values.primary_contact_id);

  return (
    <Dialog
      open={open}
      onClose={isSubmitting ? undefined : onClose}
      fullWidth
      maxWidth="md"
      aria-labelledby="lead-form-dialog-title"
    >
      <DialogTitle id="lead-form-dialog-title" sx={{ fontWeight: 700 }}>
        {isEditMode ? 'Edit Lead Details' : 'Create New Lead'}
      </DialogTitle>

      <Box component="form" onSubmit={formik.handleSubmit} noValidate>
        <DialogContent dividers>
          <Stack spacing={2.5}>
            {submitError && (
              <Alert severity="error" role="alert">
                {submitError}
              </Alert>
            )}

            <TextField
              id="lead-title"
              name="title"
              label="Lead Title"
              required
              fullWidth
              placeholder="e.g. Enterprise CRM Integration Project"
              value={formik.values.title}
              onChange={formik.handleChange}
              onBlur={formik.handleBlur}
              error={formik.touched.title && Boolean(formik.errors.title)}
              helperText={formik.touched.title && formik.errors.title}
              disabled={isSubmitting}
            />

            <TextField
              id="lead-description"
              name="description"
              label="Description & Requirements"
              fullWidth
              multiline
              minRows={3}
              placeholder="Summarize client goals, technical scope, or discovery notes..."
              value={formik.values.description}
              onChange={formik.handleChange}
              onBlur={formik.handleBlur}
              error={formik.touched.description && Boolean(formik.errors.description)}
              helperText={formik.touched.description && formik.errors.description}
              disabled={isSubmitting}
            />

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <FormControl
                  fullWidth
                  error={formik.touched.company_id && Boolean(formik.errors.company_id)}
                  disabled={isSubmitting}
                >
                  <InputLabel id="lead-company-label">Company (Optional)</InputLabel>
                  <Select
                    labelId="lead-company-label"
                    id="lead-company"
                    name="company_id"
                    label="Company (Optional)"
                    value={formik.values.company_id}
                    onChange={handleCompanyChange}
                  >
                    <MenuItem value="">No company linked</MenuItem>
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
                        : 'Optional client organization linked to this lead.')}
                  </FormHelperText>
                </FormControl>
              </Grid>

              <Grid size={{ xs: 12, sm: 6 }}>
                <FormControl
                  fullWidth
                  error={
                    formik.touched.primary_contact_id &&
                    Boolean(formik.errors.primary_contact_id)
                  }
                  disabled={isSubmitting}
                >
                  <InputLabel id="lead-contact-label">Primary Contact (Optional)</InputLabel>
                  <Select
                    labelId="lead-contact-label"
                    id="lead-contact"
                    name="primary_contact_id"
                    label="Primary Contact (Optional)"
                    value={formik.values.primary_contact_id}
                    onChange={handleContactChange}
                  >
                    <MenuItem value="">No contact linked</MenuItem>
                    {missingContactOption && (
                      <MenuItem value={formik.values.primary_contact_id}>
                        Linked Contact ({formatShortId(formik.values.primary_contact_id)})
                      </MenuItem>
                    )}
                    {filteredContacts.map((contact) => (
                      <MenuItem key={contact.id} value={contact.id}>
                        {contact.full_name}
                        {contact.email ? ` — ${contact.email}` : ''}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {(formik.touched.primary_contact_id &&
                      formik.errors.primary_contact_id) ||
                      (!canReadContacts
                        ? 'Contact directory requires contacts:read permission.'
                        : 'Selecting a company contact aligns the lead company automatically.')}
                  </FormHelperText>
                </FormControl>
              </Grid>
            </Grid>

            <Grid container spacing={2}>
              {!isEditMode && (
                <Grid size={{ xs: 12, sm: 4 }}>
                  <FormControl
                    fullWidth
                    error={formik.touched.status && Boolean(formik.errors.status)}
                    disabled={isSubmitting || !canTransitionStatus}
                  >
                    <InputLabel id="lead-status-label">Initial Status</InputLabel>
                    <Select
                      labelId="lead-status-label"
                      id="lead-status"
                      name="status"
                      label="Initial Status"
                      value={formik.values.status}
                      onChange={(e) => {
                        formik.handleChange(e);
                        if (!CLOSE_REASON_REQUIRED_STATUSES.has(e.target.value)) {
                          formik.setFieldValue('close_reason', '');
                        }
                      }}
                    >
                      {initialStatusOptions.map((option) => (
                        <MenuItem key={option.value} value={option.value}>
                          {option.label}
                        </MenuItem>
                      ))}
                    </Select>
                    <FormHelperText>
                      {formik.touched.status && formik.errors.status}
                    </FormHelperText>
                  </FormControl>
                </Grid>
              )}

              <Grid size={{ xs: 12, sm: isEditMode ? 6 : 4 }}>
                <FormControl
                  fullWidth
                  error={formik.touched.priority && Boolean(formik.errors.priority)}
                  disabled={isSubmitting}
                >
                  <InputLabel id="lead-priority-label">Priority</InputLabel>
                  <Select
                    labelId="lead-priority-label"
                    id="lead-priority"
                    name="priority"
                    label="Priority"
                    value={formik.values.priority}
                    onChange={formik.handleChange}
                  >
                    {LEAD_PRIORITY_OPTIONS.map((option) => (
                      <MenuItem key={option.value} value={option.value}>
                        {option.label}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {formik.touched.priority && formik.errors.priority}
                  </FormHelperText>
                </FormControl>
              </Grid>

              <Grid size={{ xs: 12, sm: isEditMode ? 6 : 4 }}>
                <FormControl
                  fullWidth
                  error={formik.touched.source && Boolean(formik.errors.source)}
                  disabled={isSubmitting}
                >
                  <InputLabel id="lead-source-label">Source</InputLabel>
                  <Select
                    labelId="lead-source-label"
                    id="lead-source"
                    name="source"
                    label="Source"
                    value={formik.values.source}
                    onChange={formik.handleChange}
                  >
                    {LEAD_SOURCE_OPTIONS.map((option) => (
                      <MenuItem key={option.value} value={option.value}>
                        {option.label}
                      </MenuItem>
                    ))}
                  </Select>
                  <FormHelperText>
                    {formik.touched.source && formik.errors.source}
                  </FormHelperText>
                </FormControl>
              </Grid>
            </Grid>

            {showCloseReason && (
              <TextField
                id="lead-close-reason"
                name="close_reason"
                label="Close Reason"
                required
                fullWidth
                placeholder="Explain why this lead is being marked lost or disqualified..."
                value={formik.values.close_reason}
                onChange={formik.handleChange}
                onBlur={formik.handleBlur}
                error={formik.touched.close_reason && Boolean(formik.errors.close_reason)}
                helperText={formik.touched.close_reason && formik.errors.close_reason}
                disabled={isSubmitting}
              />
            )}

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 4 }}>
                <TextField
                  id="lead-budget"
                  name="estimated_budget"
                  label="Estimated Budget"
                  fullWidth
                  inputProps={{ inputMode: 'decimal' }}
                  placeholder="e.g. 45000.00"
                  value={formik.values.estimated_budget}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={
                    formik.touched.estimated_budget &&
                    Boolean(formik.errors.estimated_budget)
                  }
                  helperText={
                    formik.touched.estimated_budget && formik.errors.estimated_budget
                  }
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 3 }}>
                <TextField
                  id="lead-currency"
                  name="currency"
                  label="Currency (ISO)"
                  required
                  fullWidth
                  inputProps={{ maxLength: 3 }}
                  value={formik.values.currency}
                  onChange={(e) =>
                    formik.setFieldValue('currency', e.target.value.toUpperCase())
                  }
                  onBlur={formik.handleBlur}
                  error={formik.touched.currency && Boolean(formik.errors.currency)}
                  helperText={formik.touched.currency && formik.errors.currency}
                  disabled={isSubmitting}
                />
              </Grid>

              <Grid size={{ xs: 12, sm: 5 }}>
                <TextField
                  id="lead-follow-up"
                  name="next_follow_up_at"
                  label="Next Follow-up"
                  type="datetime-local"
                  fullWidth
                  slotProps={{ inputLabel: { shrink: true } }}
                  value={formik.values.next_follow_up_at}
                  onChange={formik.handleChange}
                  onBlur={formik.handleBlur}
                  error={
                    formik.touched.next_follow_up_at &&
                    Boolean(formik.errors.next_follow_up_at)
                  }
                  helperText={
                    formik.touched.next_follow_up_at && formik.errors.next_follow_up_at
                  }
                  disabled={isSubmitting}
                />
              </Grid>
            </Grid>

            {!isEditMode && (
              <Box>
                {canAssignOthers && canReadUsers ? (
                  <FormControl
                    fullWidth
                    error={
                      formik.touched.assigned_to_id && Boolean(formik.errors.assigned_to_id)
                    }
                    disabled={isSubmitting}
                  >
                    <InputLabel id="lead-assignee-label">Assigned Employee</InputLabel>
                    <Select
                      labelId="lead-assignee-label"
                      id="lead-assignee"
                      name="assigned_to_id"
                      label="Assigned Employee"
                      value={formik.values.assigned_to_id}
                      onChange={formik.handleChange}
                    >
                      <MenuItem value="">Unassigned</MenuItem>
                      {eligibleAssignees.map((account) => (
                        <MenuItem key={account.id} value={account.id}>
                          {account.full_name} ({account.email})
                        </MenuItem>
                      ))}
                    </Select>
                    <FormHelperText>
                      {formik.touched.assigned_to_id && formik.errors.assigned_to_id}
                    </FormHelperText>
                  </FormControl>
                ) : (
                  <FormControl fullWidth disabled={isSubmitting}>
                    <InputLabel id="lead-self-assignee-label">Initial Owner</InputLabel>
                    <Select
                      labelId="lead-self-assignee-label"
                      id="lead-self-assignee"
                      name="assigned_to_id"
                      label="Initial Owner"
                      value={formik.values.assigned_to_id}
                      onChange={formik.handleChange}
                    >
                      <MenuItem value="">Unassigned</MenuItem>
                      {user?.id && (
                        <MenuItem value={user.id}>
                          Assign to me ({user.full_name})
                        </MenuItem>
                      )}
                    </Select>
                    <FormHelperText>
                      {canAssignOthers
                        ? 'You can assign to yourself here or specify another employee from Lead Details.'
                        : 'Assigning leads to other team members requires leads:assign permission.'}
                    </FormHelperText>
                  </FormControl>
                )}
              </Box>
            )}

            {isEditMode && (
              <Typography variant="caption" color="text.secondary">
                Pipeline status and ownership assignment are updated via their dedicated
                actions to preserve workflow and audit controls.
              </Typography>
            )}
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
                : 'Create Lead'}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
