import { brandColors } from '../../../theme/palette';

export const LEAD_STATUSES = {
  NEW: 'new',
  RESEARCHING: 'researching',
  QUALIFIED: 'qualified',
  OUTREACH_PENDING_APPROVAL: 'outreach_pending_approval',
  CONTACTED: 'contacted',
  REPLIED: 'replied',
  INTERESTED: 'interested',
  MEETING_SCHEDULED: 'meeting_scheduled',
  PROPOSAL_SENT: 'proposal_sent',
  WON: 'won',
  LOST: 'lost',
  DISQUALIFIED: 'disqualified',
};

export const LEAD_STATUS_OPTIONS = [
  { value: LEAD_STATUSES.NEW, label: 'New' },
  { value: LEAD_STATUSES.RESEARCHING, label: 'Researching' },
  { value: LEAD_STATUSES.QUALIFIED, label: 'Qualified' },
  { value: LEAD_STATUSES.OUTREACH_PENDING_APPROVAL, label: 'Outreach Pending Approval' },
  { value: LEAD_STATUSES.CONTACTED, label: 'Contacted' },
  { value: LEAD_STATUSES.REPLIED, label: 'Replied' },
  { value: LEAD_STATUSES.INTERESTED, label: 'Interested' },
  { value: LEAD_STATUSES.MEETING_SCHEDULED, label: 'Meeting Scheduled' },
  { value: LEAD_STATUSES.PROPOSAL_SENT, label: 'Proposal Sent' },
  { value: LEAD_STATUSES.WON, label: 'Won' },
  { value: LEAD_STATUSES.LOST, label: 'Lost' },
  { value: LEAD_STATUSES.DISQUALIFIED, label: 'Disqualified' },
];

export const TERMINAL_CLOSED_STATUSES = new Set([LEAD_STATUSES.WON]);
export const REOPENABLE_CLOSED_STATUSES = new Set([
  LEAD_STATUSES.LOST,
  LEAD_STATUSES.DISQUALIFIED,
]);
export const CLOSED_STATUSES = new Set([
  LEAD_STATUSES.WON,
  LEAD_STATUSES.LOST,
  LEAD_STATUSES.DISQUALIFIED,
]);
export const CLOSE_REASON_REQUIRED_STATUSES = new Set([
  LEAD_STATUSES.LOST,
  LEAD_STATUSES.DISQUALIFIED,
]);

/**
 * Authoritative frontend mirror of backend `app/modules/leads/transitions.py`.
 * Backend transition validation remains authoritative.
 */
export const LEAD_STATUS_TRANSITIONS = {
  [LEAD_STATUSES.NEW]: [
    LEAD_STATUSES.RESEARCHING,
    LEAD_STATUSES.QUALIFIED,
    LEAD_STATUSES.OUTREACH_PENDING_APPROVAL,
    LEAD_STATUSES.CONTACTED,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.RESEARCHING]: [
    LEAD_STATUSES.QUALIFIED,
    LEAD_STATUSES.OUTREACH_PENDING_APPROVAL,
    LEAD_STATUSES.CONTACTED,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.QUALIFIED]: [
    LEAD_STATUSES.OUTREACH_PENDING_APPROVAL,
    LEAD_STATUSES.CONTACTED,
    LEAD_STATUSES.MEETING_SCHEDULED,
    LEAD_STATUSES.PROPOSAL_SENT,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.OUTREACH_PENDING_APPROVAL]: [
    LEAD_STATUSES.QUALIFIED,
    LEAD_STATUSES.CONTACTED,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.CONTACTED]: [
    LEAD_STATUSES.REPLIED,
    LEAD_STATUSES.INTERESTED,
    LEAD_STATUSES.MEETING_SCHEDULED,
    LEAD_STATUSES.PROPOSAL_SENT,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.REPLIED]: [
    LEAD_STATUSES.INTERESTED,
    LEAD_STATUSES.MEETING_SCHEDULED,
    LEAD_STATUSES.PROPOSAL_SENT,
    LEAD_STATUSES.CONTACTED,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.INTERESTED]: [
    LEAD_STATUSES.MEETING_SCHEDULED,
    LEAD_STATUSES.PROPOSAL_SENT,
    LEAD_STATUSES.WON,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.MEETING_SCHEDULED]: [
    LEAD_STATUSES.INTERESTED,
    LEAD_STATUSES.PROPOSAL_SENT,
    LEAD_STATUSES.WON,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.PROPOSAL_SENT]: [
    LEAD_STATUSES.MEETING_SCHEDULED,
    LEAD_STATUSES.WON,
    LEAD_STATUSES.LOST,
    LEAD_STATUSES.DISQUALIFIED,
  ],
  [LEAD_STATUSES.WON]: [],
  [LEAD_STATUSES.LOST]: [LEAD_STATUSES.RESEARCHING, LEAD_STATUSES.QUALIFIED],
  [LEAD_STATUSES.DISQUALIFIED]: [LEAD_STATUSES.RESEARCHING, LEAD_STATUSES.QUALIFIED],
};

export function getAllowedNextStatuses(currentStatus) {
  return LEAD_STATUS_TRANSITIONS[currentStatus] || [];
}

export const LEAD_STATUS_META = {
  [LEAD_STATUSES.NEW]: {
    label: 'New',
    bg: brandColors.lightLavender,
    color: brandColors.deepPlum,
    border: brandColors.borderSubtle,
  },
  [LEAD_STATUSES.RESEARCHING]: {
    label: 'Researching',
    bg: '#F3EEF8',
    color: '#5B3475',
    border: '#DECFE8',
  },
  [LEAD_STATUSES.QUALIFIED]: {
    label: 'Qualified',
    bg: '#ECF5F2',
    color: '#1E6B52',
    border: '#BFE0D4',
  },
  [LEAD_STATUSES.OUTREACH_PENDING_APPROVAL]: {
    label: 'Outreach Pending Approval',
    bg: '#FBF4E6',
    color: '#8C5B12',
    border: '#EED9B3',
  },
  [LEAD_STATUSES.CONTACTED]: {
    label: 'Contacted',
    bg: '#EEF4FB',
    color: '#20518A',
    border: '#C6D9F0',
  },
  [LEAD_STATUSES.REPLIED]: {
    label: 'Replied',
    bg: '#EAF4F9',
    color: '#145D78',
    border: '#BDE0EE',
  },
  [LEAD_STATUSES.INTERESTED]: {
    label: 'Interested',
    bg: '#EDF6EC',
    color: '#276729',
    border: '#C2DEC0',
  },
  [LEAD_STATUSES.MEETING_SCHEDULED]: {
    label: 'Meeting Scheduled',
    bg: '#F1ECF7',
    color: brandColors.deepPlum,
    border: '#D6C4E3',
  },
  [LEAD_STATUSES.PROPOSAL_SENT]: {
    label: 'Proposal Sent',
    bg: '#EFE7F3',
    color: '#51234B',
    border: '#D1B9DC',
  },
  [LEAD_STATUSES.WON]: {
    label: 'Won',
    bg: '#E6F4EC',
    color: '#18633C',
    border: '#A9D7BE',
  },
  [LEAD_STATUSES.LOST]: {
    label: 'Lost',
    bg: 'rgba(178, 71, 80, 0.12)',
    color: brandColors.mutedRedDark,
    border: 'rgba(178, 71, 80, 0.28)',
  },
  [LEAD_STATUSES.DISQUALIFIED]: {
    label: 'Disqualified',
    bg: 'rgba(178, 71, 80, 0.08)',
    color: brandColors.mutedRed,
    border: 'rgba(178, 71, 80, 0.22)',
  },
};

export const LEAD_PRIORITY_OPTIONS = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'urgent', label: 'Urgent' },
];

export const LEAD_PRIORITY_META = {
  low: {
    label: 'Low',
    bg: '#F3F2F5',
    color: '#5E5763',
    border: '#DDD9E2',
  },
  medium: {
    label: 'Medium',
    bg: '#EEF3F9',
    color: '#2B5382',
    border: '#C8D8EC',
  },
  high: {
    label: 'High',
    bg: '#FDF3E6',
    color: '#8E5312',
    border: '#EED0AA',
  },
  urgent: {
    label: 'Urgent',
    bg: 'rgba(178, 71, 80, 0.14)',
    color: brandColors.mutedRedDark,
    border: 'rgba(178, 71, 80, 0.3)',
  },
};

export const LEAD_SOURCE_OPTIONS = [
  { value: 'inbound_website', label: 'Inbound Website' },
  { value: 'referral', label: 'Referral' },
  { value: 'linkedin', label: 'LinkedIn' },
  { value: 'cold_outreach', label: 'Cold Outreach' },
  { value: 'upwork_clutch', label: 'Upwork / Clutch' },
  { value: 'partner', label: 'Partner' },
  { value: 'other', label: 'Other' },
];

export const LEAD_SOURCE_LABELS = Object.fromEntries(
  LEAD_SOURCE_OPTIONS.map((item) => [item.value, item.label])
);

export const MANUAL_ACTIVITY_TYPE_OPTIONS = [
  { value: 'note', label: 'Note' },
  { value: 'call', label: 'Call' },
  { value: 'email_logged', label: 'Email Logged' },
  { value: 'whatsapp_logged', label: 'WhatsApp Logged' },
  { value: 'meeting', label: 'Meeting' },
  { value: 'follow_up', label: 'Follow-up' },
];

export const ALL_ACTIVITY_TYPE_OPTIONS = [
  ...MANUAL_ACTIVITY_TYPE_OPTIONS,
  { value: 'lead_created', label: 'Lead Created' },
  { value: 'lead_updated', label: 'Lead Updated' },
  { value: 'status_changed', label: 'Status Changed' },
  { value: 'assignment_changed', label: 'Assignment Changed' },
  { value: 'lead_archived', label: 'Lead Archived' },
];

export const ACTIVITY_TYPE_LABELS = Object.fromEntries(
  ALL_ACTIVITY_TYPE_OPTIONS.map((item) => [item.value, item.label])
);

export function formatLeadStatusLabel(status) {
  return LEAD_STATUS_META[status]?.label || status || 'Unknown';
}

export function formatLeadPriorityLabel(priority) {
  return LEAD_PRIORITY_META[priority]?.label || priority || 'Medium';
}

export function formatLeadSourceLabel(source) {
  return LEAD_SOURCE_LABELS[source] || source || 'Other';
}

export function formatActivityTypeLabel(activityType) {
  return ACTIVITY_TYPE_LABELS[activityType] || activityType || 'Activity';
}

export function formatBudget(amount, currency = 'USD') {
  if (amount === null || amount === undefined || amount === '') {
    return '—';
  }
  const numeric = Number(amount);
  if (!Number.isFinite(numeric)) {
    return `${currency || 'USD'} ${amount}`;
  }
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 2,
    }).format(numeric);
  } catch {
    return `${currency || 'USD'} ${numeric.toLocaleString('en-US', {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    })}`;
  }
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

export function toDatetimeLocalValue(isoString) {
  if (!isoString) {
    return '';
  }
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return '';
  }
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

export function toUtcIsoOrNull(localDatetime) {
  if (!localDatetime || !String(localDatetime).trim()) {
    return null;
  }
  const parsed = new Date(localDatetime);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  return parsed.toISOString();
}
