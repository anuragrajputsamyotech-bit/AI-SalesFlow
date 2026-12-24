import Chip from '@mui/material/Chip';

import { COMPANY_SIZE_META } from '../constants/companyConstants';

export default function CompanySizeChip({ companySize, size = 'small' }) {
  if (!companySize) {
    return null;
  }

  const meta = COMPANY_SIZE_META[companySize] || {
    label: companySize,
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
