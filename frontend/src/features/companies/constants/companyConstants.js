import { brandColors } from '../../../theme/palette';

export const COMPANY_SIZES = {
  STARTUP: 'startup',
  SMALL: 'small',
  MEDIUM: 'medium',
  ENTERPRISE: 'enterprise',
};

export const COMPANY_SIZE_OPTIONS = [
  { value: COMPANY_SIZES.STARTUP, label: 'Startup' },
  { value: COMPANY_SIZES.SMALL, label: 'Small' },
  { value: COMPANY_SIZES.MEDIUM, label: 'Medium' },
  { value: COMPANY_SIZES.ENTERPRISE, label: 'Enterprise' },
];

export const COMPANY_SIZE_META = {
  [COMPANY_SIZES.STARTUP]: {
    label: 'Startup',
    bg: brandColors.lightLavender,
    color: brandColors.deepPlum,
    border: brandColors.borderSubtle,
  },
  [COMPANY_SIZES.SMALL]: {
    label: 'Small',
    bg: '#EEF4FB',
    color: '#20518A',
    border: '#C6D9F0',
  },
  [COMPANY_SIZES.MEDIUM]: {
    label: 'Medium',
    bg: '#ECF5F2',
    color: '#1E6B52',
    border: '#BFE0D4',
  },
  [COMPANY_SIZES.ENTERPRISE]: {
    label: 'Enterprise',
    bg: '#F3EEF8',
    color: '#51234B',
    border: '#D6C4E3',
  },
};

export function formatCompanySizeLabel(size) {
  if (!size) {
    return '—';
  }
  return COMPANY_SIZE_META[size]?.label || size;
}

export function formatDateTime(value) {
  if (!value) {
    return '—';
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return '—';
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}

export function formatShortId(uuid) {
  if (!uuid) {
    return '';
  }
  return `${String(uuid).slice(0, 8)}...`;
}
