import * as Yup from 'yup';

import {
  CLOSE_REASON_REQUIRED_STATUSES,
  CLOSED_STATUSES,
  LEAD_PRIORITY_OPTIONS,
  LEAD_SOURCE_OPTIONS,
  LEAD_STATUS_OPTIONS,
  MANUAL_ACTIVITY_TYPE_OPTIONS,
} from '../constants/leadConstants';

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

const PRIORITY_VALUES = LEAD_PRIORITY_OPTIONS.map((o) => o.value);
const SOURCE_VALUES = LEAD_SOURCE_OPTIONS.map((o) => o.value);
const STATUS_VALUES = LEAD_STATUS_OPTIONS.map((o) => o.value);
const MANUAL_ACTIVITY_VALUES = MANUAL_ACTIVITY_TYPE_OPTIONS.map((o) => o.value);

function optionalUuidTest(label) {
  return Yup.string()
    .trim()
    .test('valid-uuid', `${label} must be a valid UUID.`, (val) => {
      if (!val) {
        return true;
      }
      return UUID_REGEX.test(val);
    });
}

const estimatedBudgetSchema = Yup.string()
  .trim()
  .test('non-negative-decimal', 'Estimated budget must be a non-negative number.', (val) => {
    if (!val) {
      return true;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(val)) {
      return false;
    }
    const num = Number(val);
    return Number.isFinite(num) && num >= 0 && num < 10_000_000_000;
  });

const currencySchema = Yup.string()
  .trim()
  .matches(/^[A-Za-z]{3}$/, 'Currency must be a 3-letter ISO code (e.g. USD).')
  .required('Currency is required.');

const baseEditableFields = {
  title: Yup.string()
    .trim()
    .required('Lead title is required.')
    .max(200, 'Lead title must not exceed 200 characters.'),
  description: Yup.string().nullable(),
  company_id: optionalUuidTest('Company'),
  primary_contact_id: optionalUuidTest('Primary contact'),
  priority: Yup.string().oneOf(PRIORITY_VALUES, 'Select a valid priority.').required(),
  source: Yup.string().oneOf(SOURCE_VALUES, 'Select a valid lead source.').required(),
  estimated_budget: estimatedBudgetSchema,
  currency: currencySchema,
  next_follow_up_at: Yup.string()
    .trim()
    .test('valid-date', 'Enter a valid follow-up date and time.', (val) => {
      if (!val) {
        return true;
      }
      return !Number.isNaN(new Date(val).getTime());
    }),
};

export const leadCreateValidationSchema = Yup.object({
  ...baseEditableFields,
  status: Yup.string().oneOf(STATUS_VALUES, 'Select a valid status.').required(),
  assigned_to_id: optionalUuidTest('Assignee'),
  close_reason: Yup.string()
    .trim()
    .max(300, 'Close reason must not exceed 300 characters.')
    .when('status', {
      is: (status) => CLOSE_REASON_REQUIRED_STATUSES.has(status),
      then: (schema) =>
        schema.required('Close reason is required when creating a lost or disqualified lead.'),
      otherwise: (schema) =>
        schema.test(
          'close-reason-closed-only',
          'Close reason is only allowed for closed lead statuses.',
          (val, ctx) => {
            if (!val) {
              return true;
            }
            return CLOSED_STATUSES.has(ctx.parent.status);
          }
        ),
    }),
});

export const leadEditValidationSchema = Yup.object(baseEditableFields);

export const leadStatusValidationSchema = Yup.object({
  status: Yup.string().oneOf(STATUS_VALUES, 'Select a valid status.').required('Status is required.'),
  close_reason: Yup.string()
    .trim()
    .max(300, 'Close reason must not exceed 300 characters.')
    .when('status', {
      is: (status) => CLOSE_REASON_REQUIRED_STATUSES.has(status),
      then: (schema) =>
        schema.required('Close reason is required when transitioning to lost or disqualified.'),
      otherwise: (schema) => schema,
    }),
});

export const leadAssignValidationSchema = Yup.object({
  assigned_to_id: optionalUuidTest('Assignee ID'),
});

export const leadActivityValidationSchema = Yup.object({
  activity_type: Yup.string()
    .oneOf(MANUAL_ACTIVITY_VALUES, 'Select a valid activity type.')
    .required('Activity type is required.'),
  summary: Yup.string()
    .trim()
    .required('Activity summary is required.')
    .max(255, 'Activity summary must not exceed 255 characters.'),
  details: Yup.string().nullable(),
  occurred_at: Yup.string()
    .trim()
    .test('valid-date', 'Enter a valid occurrence date and time.', (val) => {
      if (!val) {
        return true;
      }
      return !Number.isNaN(new Date(val).getTime());
    }),
});
