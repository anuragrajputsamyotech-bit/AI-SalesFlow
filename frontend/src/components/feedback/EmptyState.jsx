import { isValidElement } from 'react';
import { Box, Stack, Typography } from '@mui/material';
import InboxOutlinedIcon from '@mui/icons-material/InboxOutlined';

function renderEmptyIcon(icon) {
  if (!icon) {
    return <InboxOutlinedIcon fontSize="small" />;
  }
  if (isValidElement(icon)) {
    return icon;
  }
  const IconComponent = icon;
  return <IconComponent fontSize="small" />;
}

export default function EmptyState({
  icon,
  title,
  description,
  action,
  compact = false,
}) {
  return (
    <Box
      sx={{
        textAlign: 'center',
        py: compact ? 3.5 : 5,
        px: 2.5,
        borderRadius: 2,
        bgcolor: 'background.default',
        border: '1px dashed',
        borderColor: 'divider',
      }}
    >
      <Stack alignItems="center" spacing={1.25} maxWidth={420} mx="auto">
        <Box
          sx={{
            width: 44,
            height: 44,
            borderRadius: '50%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            bgcolor: 'secondary.light',
            color: 'primary.main',
          }}
        >
          {renderEmptyIcon(icon)}
        </Box>
        <Typography variant="h6" color="text.primary">
          {title}
        </Typography>
        {description && (
          <Typography variant="body2" color="text.secondary">
            {description}
          </Typography>
        )}
        {action && <Box sx={{ pt: 0.75 }}>{action}</Box>}
      </Stack>
    </Box>
  );
}
