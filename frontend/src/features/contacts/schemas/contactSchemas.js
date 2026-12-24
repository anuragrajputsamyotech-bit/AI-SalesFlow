import * as Yup from 'yup';

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const EMAIL_REGEX =
  /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$/;
const PHONE_ALLOWED_REGEX = /^[+0-9()\-\s.]{3,32}$/;

function isValidHttpUrl(value, { requireLinkedin = false } = {}) {
  if (!value) {
    return true;
  }
  const trimmed = value.trim();
  if (!trimmed) {
    return true;
  }
  if (/\s/.test(trimmed)) {
    return false;
  }
  try {
    const parsed = new URL(trimmed);
    const protocol = parsed.protocol.toLowerCase();
    if (protocol !== 'http:' && protocol !== 'https:') {
      return false;
    }
    const hostname = parsed.hostname.toLowerCase();
    if (!hostname || (!hostname.includes('.') && hostname !== 'localhost')) {
      return false;
    }
    if (
      requireLinkedin &&
      hostname !== 'linkedin.com' &&
      !hostname.endsWith('.linkedin.com')
    ) {
      return false;
    }
    return true;
  } catch {
    return false;
  }
}

export const contactValidationSchema = Yup.object({
  full_name: Yup.string()
    .trim()
    .required('Full name is required.')
    .max(150, 'Full name must not exceed 150 characters.'),
  company_id: Yup.string()
    .trim()
    .test('valid-company-uuid', 'Company must be a valid UUID.', (val) => {
      if (!val) {
        return true;
      }
      return UUID_REGEX.test(val);
    }),
  email: Yup.string()
    .trim()
    .max(255, 'Email must not exceed 255 characters.')
    .test('valid-email', 'Invalid email address format.', (val) => {
      if (!val) {
        return true;
      }
      const lower = val.toLowerCase();
      if (!EMAIL_REGEX.test(lower)) {
        return false;
      }
      const localPart = lower.split('@')[0];
      return !(
        localPart.length > 64 ||
        localPart.startsWith('.') ||
        localPart.endsWith('.') ||
        localPart.includes('..')
      );
    }),
  phone: Yup.string()
    .trim()
    .max(32, 'Phone must not exceed 32 characters.')
    .test('valid-phone', 'Invalid phone number format (at least 3 digits).', (val) => {
      if (!val) {
        return true;
      }
      if (!PHONE_ALLOWED_REGEX.test(val)) {
        return false;
      }
      const digits = (val.match(/\d/g) || []).length;
      return digits >= 3;
    }),
  job_title: Yup.string()
    .trim()
    .max(120, 'Job title must not exceed 120 characters.'),
  linkedin_url: Yup.string()
    .trim()
    .max(500, 'LinkedIn URL must not exceed 500 characters.')
    .test('valid-linkedin-url', 'LinkedIn URL must be a valid linkedin.com URL.', (val) =>
      isValidHttpUrl(val, { requireLinkedin: true })
    ),
  is_primary: Yup.boolean()
    .required()
    .test(
      'primary-requires-company',
      'A primary contact must be associated with a company.',
      function checkCompany(val) {
        if (!val) {
          return true;
        }
        return Boolean(this.parent.company_id && this.parent.company_id.trim());
      }
    ),
  notes: Yup.string().nullable(),
});
