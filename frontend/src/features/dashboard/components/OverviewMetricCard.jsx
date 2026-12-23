import Box from '@mui/material/Box';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';

import { brandColors } from '../../../theme/palette';

export default function OverviewMetricCard({
  title,
  value = '--',
  statusLabel = 'Awaiting API',
  helperText,
  icon: Icon,
}) {
  return (
    <Card sx={{ height: '100%' }}>
      <CardContent sx={{ p: 2.5, height: '100%' }}>
        <Stack spacing={1.75} justifyContent="space-between" height="100%">
          <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
            <Typography variant="body2" color="text.secondary" fontWeight={600}>
              {title}
            </Typography>
            {Icon ? (
              <Box
                sx={{
                  width: 34,
                  height: 34,
                  borderRadius: 1.5,
                  bgcolor: brandColors.lightLavender,
                  color: brandColors.deepPlum,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}
              >
                <Icon fontSize="small" />
              </Box>
            ) : null}
          </Stack>

          <Stack direction="row" alignItems="baseline" justifyContent="space-between" spacing={1}>
            <Typography variant="h4" component="p" fontWeight={700} color="text.primary">
              {value}
            </Typography>
            <Chip
              label={statusLabel}
              size="small"
              variant="outlined"
              sx={{
                borderColor: brandColors.borderSubtle,
                color: 'text.secondary',
                bgcolor: brandColors.workspaceBg,
                fontWeight: 500,
              }}
            />
          </Stack>

          {helperText ? (
            <Typography variant="caption" color="text.secondary" sx={{ lineHeight: 1.45 }}>
              {helperText}
            </Typography>
          ) : null}
        </Stack>
      </CardContent>
    </Card>
  );
}
