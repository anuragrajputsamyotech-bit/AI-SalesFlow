import { Card, CardContent, CardHeader, Divider } from '@mui/material';

export default function SectionCard({
  title,
  subtitle,
  action,
  children,
  contentSx,
  sx,
}) {
  return (
    <Card sx={sx}>
      {(title || subtitle || action) && (
        <>
          <CardHeader
            title={title}
            subheader={subtitle}
            action={action}
            titleTypographyProps={{ variant: 'h5' }}
            subheaderTypographyProps={{ variant: 'body2', sx: { mt: 0.25 } }}
            sx={{ px: 2.5, py: 2 }}
          />
          <Divider />
        </>
      )}
      <CardContent sx={{ p: 2.5, '&:last-child': { pb: 2.5 }, ...contentSx }}>
        {children}
      </CardContent>
    </Card>
  );
}
