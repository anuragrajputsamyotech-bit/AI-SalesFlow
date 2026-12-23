import Box from '@mui/material/Box';
import Chip from '@mui/material/Chip';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import SectionCard from '../../../components/common/SectionCard';
import { brandColors } from '../../../theme/palette';

const PIPELINE_STAGE_SKELETON = [
  { stage: 'New', count: 0 },
  { stage: 'Contacted', count: 0 },
  { stage: 'Qualified', count: 0 },
  { stage: 'Proposal', count: 0 },
  { stage: 'Won', count: 0 },
];

export default function PipelineOverviewCard() {
  return (
    <SectionCard
      title="Pipeline Stage Overview"
      subtitle="CRM stage distribution will populate once Lead analytics endpoints are connected."
      action={
        <Chip
          label="API Integration Pending"
          size="small"
          sx={{
            bgcolor: brandColors.lightLavender,
            color: brandColors.deepPlum,
            fontWeight: 600,
          }}
        />
      }
      sx={{ height: '100%' }}
    >
      <Stack spacing={2}>
        <Box
          sx={{
            position: 'relative',
            width: '100%',
            height: 240,
            borderRadius: 1.5,
            border: `1px dashed ${brandColors.borderSubtle}`,
            bgcolor: brandColors.workspaceBg,
            px: 1.5,
            pt: 2,
            pb: 1,
          }}
        >
          <ResponsiveContainer width="100%" height="100%" minWidth={220} minHeight={180}>
            <BarChart
              data={PIPELINE_STAGE_SKELETON}
              margin={{ top: 8, right: 12, left: -16, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={brandColors.borderSubtle} vertical={false} />
              <XAxis
                dataKey="stage"
                tick={{ fill: brandColors.textSecondary, fontSize: 12 }}
                axisLine={{ stroke: brandColors.borderSubtle }}
                tickLine={false}
              />
              <YAxis
                domain={[0, 10]}
                allowDecimals={false}
                tick={{ fill: brandColors.textSecondary, fontSize: 12 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: 'rgba(81, 35, 75, 0.05)' }}
                formatter={() => ['Not connected', 'Leads']}
              />
              <Bar dataKey="count" fill={brandColors.deepPlum} radius={[6, 6, 0, 0]} barSize={32} />
            </BarChart>
          </ResponsiveContainer>

          <Box
            sx={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              pointerEvents: 'none',
              px: 3,
            }}
          >
            <Box
              sx={{
                px: 2.5,
                py: 1.5,
                borderRadius: 2,
                bgcolor: 'rgba(255, 255, 255, 0.94)',
                border: `1px solid ${brandColors.borderSubtle}`,
                textAlign: 'center',
                maxWidth: 360,
              }}
            >
              <Typography variant="subtitle2" fontWeight={700} color="text.primary">
                No pipeline data synced yet
              </Typography>
              <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
                This workspace displays live stage metrics after Lead Management UI connects to{' '}
                <code>/api/v1/leads</code>.
              </Typography>
            </Box>
          </Box>
        </Box>
      </Stack>
    </SectionCard>
  );
}
