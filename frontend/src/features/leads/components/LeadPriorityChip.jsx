import Chip from '@mui/material/Chip';

import { LEAD_PRIORITY_META } from '../constants/leadConstants';

export default function LeadPriorityChip({ priority, size = 'small' }) {
  const meta = LEAD_PRIORITY_META[priority] || LEAD_PRIORITY_META.medium;

  return (
    <Chip
      label={meta.label}
      size={size}
      sx={{
        bgcolor: meta.bg,
        color: meta.color,
        border: `1px solid ${meta.border}`,
        fontWeight: 600,
        fontSize: size === 'small' ? '0.75rem' : '0.8125rem',
      }}
    />
  );
}
