import * as Yup from 'yup';

import { COMPANY_SIZE_OPTIONS } from '../constants/companyConstants';

const DOMAIN_REGEX =
  /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$/i;

const COMPANY_SIZE_VALUES = COMPANY_SIZE_OPTIONS.map((o) => o.value);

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

export const companyValidationSchema = Yup.object({
  name: Yup.string()
    .trim()
    .required('Company name is required.')
    .max(200, 'Company name must not exceed 200 characters.'),
  website: Yup.string()
    .trim()
    .max(255, 'Website URL must not exceed 255 characters.')
    .test('valid-website-url', 'Website must be a valid http or https URL.', (val) =>
      isValidHttpUrl(val)
    ),
  domain: Yup.string()
    .trim()
    .max(255, 'Domain must not exceed 255 characters.')
    .test(
      'valid-domain',
      'Domain must be a valid hostname (for example, acme.com).',
      (val) => {
        if (!val) {
          return true;
        }
        return DOMAIN_REGEX.test(val.trim());
      }
    ),
  industry: Yup.string()
    .trim()
    .max(100, 'Industry must not exceed 100 characters.'),
  company_size: Yup.string()
    .oneOf(['', ...COMPANY_SIZE_VALUES], 'Select a valid company size.')
    .nullable(),
  country: Yup.string()
    .trim()
    .max(100, 'Country must not exceed 100 characters.'),
  city: Yup.string()
    .trim()
    .max(100, 'City must not exceed 100 characters.'),
  linkedin_url: Yup.string()
    .trim()
    .max(500, 'LinkedIn URL must not exceed 500 characters.')
    .test('valid-linkedin-url', 'LinkedIn URL must be a valid linkedin.com URL.', (val) =>
      isValidHttpUrl(val, { requireLinkedin: true })
    ),
  description: Yup.string().nullable(),
});
