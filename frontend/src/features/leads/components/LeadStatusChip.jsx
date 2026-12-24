import Chip from '@mui/material/Chip';

import { LEAD_STATUS_META } from '../constants/leadConstants';

export default function LeadStatusChip({ status, size = 'small' }) {
  const meta = LEAD_STATUS_META[status] || {
    label: status || 'Unknown',
    bg: '#F3F2F5',
    color: '#4B4453',
    border: '#DDD9E2',
  };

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
