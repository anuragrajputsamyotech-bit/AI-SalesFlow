import { useEffect, useMemo, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import AssignmentIndOutlinedIcon from '@mui/icons-material/AssignmentIndOutlined';
import ClearRoundedIcon from '@mui/icons-material/ClearRounded';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import RefreshRoundedIcon from '@mui/icons-material/RefreshRounded';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import SwapHorizOutlinedIcon from '@mui/icons-material/SwapHorizOutlined';
import TrackChangesOutlinedIcon from '@mui/icons-material/TrackChangesOutlined';
import VisibilityOutlinedIcon from '@mui/icons-material/VisibilityOutlined';
import {
  Alert,
  Box,
  Button,
  Chip,
  FormControl,
  FormControlLabel,
  IconButton,
  InputAdornment,
  InputLabel,
  MenuItem,
  Select,
  Snackbar,
  Stack,
  Switch,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import { DataGrid } from '@mui/x-data-grid';

import PageHeader from '../../../components/common/PageHeader';
import SectionCard from '../../../components/common/SectionCard';
import EmptyState from '../../../components/feedback/EmptyState';
import ErrorState from '../../../components/feedback/ErrorState';
import LoadingState from '../../../components/feedback/LoadingState';
import { extractApiErrorMessage } from '../../../services/api/errorUtils';
import { brandColors } from '../../../theme/palette';
import { formatScopeLabel, PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import LeadArchiveDialog from '../components/LeadArchiveDialog';
import LeadAssignDialog from '../components/LeadAssignDialog';
import LeadFormDialog from '../components/LeadFormDialog';
import LeadPriorityChip from '../components/LeadPriorityChip';
import LeadStatusChip from '../components/LeadStatusChip';
import LeadStatusDialog from '../components/LeadStatusDialog';
import {
  formatBudget,
  formatDateTime,
  formatLeadSourceLabel,
  formatShortId,
  LEAD_PRIORITY_OPTIONS,
  LEAD_SOURCE_OPTIONS,
  LEAD_STATUS_OPTIONS,
  TERMINAL_CLOSED_STATUSES,
} from '../constants/leadConstants';
import {
  useLeadReferenceOptions,
  useLeadsListQuery,
} from '../hooks/useLeadsQueries';

export default function LeadsPage() {
  const { user, can, scopeOf } = useAuth();
  const canReadLeads = can(PERMISSIONS.LEADS_READ);
  const canCreateLead = can(PERMISSIONS.LEADS_CREATE);
  const canUpdateLead = can(PERMISSIONS.LEADS_UPDATE);
  const canAssignLead = can(PERMISSIONS.LEADS_ASSIGN);
  const canTransitionLead = can(PERMISSIONS.LEADS_TRANSITION_STATUS);
  const canArchiveLead = can(PERMISSIONS.LEADS_ARCHIVE);
  const readScope = scopeOf(PERMISSIONS.LEADS_READ);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [assignedToFilter, setAssignedToFilter] = useState('');
  const [onlyMyAssigned, setOnlyMyAssigned] = useState(false);
  const [archivedMode, setArchivedMode] = useState('active');

  const [formOpen, setFormOpen] = useState(false);
  const [editingLead, setEditingLead] = useState(null);
  const [statusLead, setStatusLead] = useState(null);
  const [assignLead, setAssignLead] = useState(null);
  const [archiveLead, setArchiveLead] = useState(null);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      const next = searchInput.trim();
      setDebouncedSearch(next);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const effectiveAssignedToId = onlyMyAssigned
    ? user?.id
    : assignedToFilter || undefined;

  const isArchivedParam =
    archivedMode === 'active'
      ? false
      : archivedMode === 'archived'
        ? true
        : undefined;

  const queryFilters = useMemo(
    () => ({
      page,
      page_size: pageSize,
      search: debouncedSearch || undefined,
      status: statusFilter || undefined,
      priority: priorityFilter || undefined,
      source: sourceFilter || undefined,
      assigned_to_id: effectiveAssignedToId,
      is_archived: isArchivedParam,
    }),
    [
      page,
      pageSize,
      debouncedSearch,
      statusFilter,
      priorityFilter,
      sourceFilter,
      effectiveAssignedToId,
      isArchivedParam,
    ]
  );

  const leadsQuery = useLeadsListQuery(queryFilters, { enabled: canReadLeads });
  const references = useLeadReferenceOptions();
  const { companyMap, contactMap, userMap, users, canReadUsers } = references;

  const hasActiveFilters = Boolean(
    debouncedSearch ||
      statusFilter ||
      priorityFilter ||
      sourceFilter ||
      assignedToFilter ||
      onlyMyAssigned ||
      archivedMode !== 'active'
  );

  const handleResetFilters = () => {
    setSearchInput('');
    setDebouncedSearch('');
    setStatusFilter('');
    setPriorityFilter('');
    setSourceFilter('');
    setAssignedToFilter('');
    setOnlyMyAssigned(false);
    setArchivedMode('active');
    setPage(1);
  };

  const handleMutationSuccess = (_, message) => {
    setFeedback({ severity: 'success', message });
  };

  const columns = useMemo(
    () => [
      {
        field: 'title',
        headerName: 'Lead',
        minWidth: 230,
        flex: 1.4,
        sortable: false,
        renderCell: ({ row }) => (
          <Stack
            direction="row"
            alignItems="center"
            spacing={1}
            sx={{ height: '100%', overflow: 'hidden' }}
          >
            <Typography
              component={RouterLink}
              to={`/leads/${row.id}`}
              variant="body2"
              fontWeight={600}
              noWrap
              sx={{
                color: brandColors.deepPlum,
                textDecoration: 'none',
                '&:hover': { textDecoration: 'underline' },
              }}
            >
              {row.title}
            </Typography>
            {row.is_archived && (
              <Chip
                label="Archived"
                size="small"
                sx={{ height: 20, fontSize: '0.6875rem' }}
              />
            )}
          </Stack>
        ),
      },
      {
        field: 'company_id',
        headerName: 'Company',
        minWidth: 160,
        flex: 1,
        sortable: false,
        renderCell: ({ value }) => {
          if (!value) {
            return (
              <Typography variant="body2" color="text.secondary">
                —
              </Typography>
            );
          }
          const company = companyMap.get(value);
          return (
            <Typography variant="body2" noWrap>
              {company ? company.name : `Company ${formatShortId(value)}`}
            </Typography>
          );
        },
      },
      {
        field: 'primary_contact_id',
        headerName: 'Primary Contact',
        minWidth: 160,
        flex: 1,
        sortable: false,
        renderCell: ({ value }) => {
          if (!value) {
            return (
              <Typography variant="body2" color="text.secondary">
                —
              </Typography>
            );
          }
          const contact = contactMap.get(value);
          return (
            <Typography variant="body2" noWrap>
              {contact ? contact.full_name : `Contact ${formatShortId(value)}`}
            </Typography>
          );
        },
      },
      {
        field: 'status',
        headerName: 'Status',
        minWidth: 170,
        sortable: false,
        renderCell: ({ value }) => <LeadStatusChip status={value} />,
      },
      {
        field: 'priority',
        headerName: 'Priority',
        minWidth: 115,
        sortable: false,
        renderCell: ({ value }) => <LeadPriorityChip priority={value} />,
      },
      {
        field: 'source',
        headerName: 'Source',
        minWidth: 135,
        sortable: false,
        valueFormatter: (value) => formatLeadSourceLabel(value),
      },
      {
        field: 'assigned_to_id',
        headerName: 'Assigned To',
        minWidth: 155,
        flex: 0.9,
        sortable: false,
        renderCell: ({ value }) => {
          if (!value) {
            return (
              <Typography variant="body2" color="text.secondary">
                Unassigned
              </Typography>
            );
          }
          const assignee = userMap.get(value);
          return (
            <Typography variant="body2" noWrap>
              {assignee ? assignee.full_name : `User ${formatShortId(value)}`}
            </Typography>
          );
        },
      },
      {
        field: 'estimated_budget',
        headerName: 'Est. Budget',
        minWidth: 130,
        sortable: false,
        renderCell: ({ row }) => (
          <Typography variant="body2" fontWeight={500}>
            {formatBudget(row.estimated_budget, row.currency)}
          </Typography>
        ),
      },
      {
        field: 'next_follow_up_at',
        headerName: 'Next Follow-up',
        minWidth: 165,
        sortable: false,
        valueFormatter: (value) => formatDateTime(value),
      },
      {
        field: 'created_at',
        headerName: 'Created',
        minWidth: 165,
        sortable: false,
        valueFormatter: (value) => formatDateTime(value),
      },
      {
        field: 'actions',
        headerName: 'Actions',
        minWidth: 185,
        align: 'right',
        headerAlign: 'right',
        sortable: false,
        filterable: false,
        renderCell: ({ row }) => {
          const isTerminal = TERMINAL_CLOSED_STATUSES.has(row.status);
          return (
            <Stack
              direction="row"
              spacing={0.25}
              alignItems="center"
              justifyContent="flex-end"
              sx={{ width: '100%', height: '100%' }}
            >
              <Tooltip title="View lead details">
                <IconButton
                  component={RouterLink}
                  to={`/leads/${row.id}`}
                  size="small"
                  aria-label={`View ${row.title}`}
                >
                  <VisibilityOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>

              {canUpdateLead && !row.is_archived && (
                <Tooltip title="Edit lead">
                  <IconButton
                    size="small"
                    aria-label={`Edit ${row.title}`}
                    onClick={() => {
                      setEditingLead(row);
                      setFormOpen(true);
                    }}
                  >
                    <EditOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}

              {canTransitionLead && !row.is_archived && !isTerminal && (
                <Tooltip title="Update status">
                  <IconButton
                    size="small"
                    aria-label={`Transition status for ${row.title}`}
                    onClick={() => setStatusLead(row)}
                  >
                    <SwapHorizOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}

              {canAssignLead && !row.is_archived && (
                <Tooltip title="Assign owner">
                  <IconButton
                    size="small"
                    aria-label={`Assign ${row.title}`}
                    onClick={() => setAssignLead(row)}
                  >
                    <AssignmentIndOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}

              {canArchiveLead && !row.is_archived && (
                <Tooltip title="Archive lead">
                  <IconButton
                    size="small"
                    color="error"
                    aria-label={`Archive ${row.title}`}
                    onClick={() => setArchiveLead(row)}
                  >
                    <ArchiveOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}
            </Stack>
          );
        },
      },
    ],
    [
      companyMap,
      contactMap,
      userMap,
      canUpdateLead,
      canTransitionLead,
      canAssignLead,
      canArchiveLead,
    ]
  );

  if (!canReadLeads) {
    return (
      <Box>
        <PageHeader
          title="Leads"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Leads' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include leads:read access. Contact an administrator if you need access to the sales pipeline."
            action={
              <Button component={RouterLink} to="/dashboard" variant="outlined">
                Return to Dashboard
              </Button>
            }
          />
        </SectionCard>
      </Box>
    );
  }

  const leads = leadsQuery.data?.items || [];
  const totalRows = leadsQuery.data?.total ?? 0;

  return (
    <Box>
      <PageHeader
        title="Leads"
        subtitle="Manage sales opportunities, pipeline qualification, ownership, and client activity."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Leads' },
        ]}
        actions={
          <Stack direction="row" spacing={1.25} alignItems="center" flexWrap="wrap">
            {readScope && (
              <Chip
                label={`Visibility: ${formatScopeLabel(readScope)}`}
                size="small"
                sx={{
                  bgcolor: brandColors.lightLavender,
                  color: brandColors.deepPlum,
                  fontWeight: 600,
                }}
              />
            )}

            <Button
              variant="outlined"
              startIcon={<RefreshRoundedIcon />}
              onClick={() => leadsQuery.refetch()}
              disabled={leadsQuery.isFetching}
            >
              Refresh
            </Button>

            {canCreateLead && (
              <Button
                variant="contained"
                startIcon={<AddRoundedIcon />}
                onClick={() => {
                  setEditingLead(null);
                  setFormOpen(true);
                }}
              >
                Create Lead
              </Button>
            )}
          </Stack>
        }
      />

      <Stack spacing={2.5}>
        {/* Search & filters */}
        <SectionCard contentSx={{ p: 2.25 }}>
          <Stack spacing={2}>
            <Stack
              direction={{ xs: 'column', lg: 'row' }}
              spacing={1.5}
              alignItems={{ xs: 'stretch', lg: 'center' }}
            >
              <TextField
                id="leads-search-input"
                size="small"
                placeholder="Search leads by title or description..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                sx={{ flex: 1, minWidth: 220 }}
                slotProps={{
                  input: {
                    startAdornment: (
                      <InputAdornment position="start">
                        <SearchRoundedIcon fontSize="small" color="action" />
                      </InputAdornment>
                    ),
                    endAdornment: searchInput ? (
                      <InputAdornment position="end">
                        <IconButton
                          size="small"
                          aria-label="Clear search"
                          onClick={() => setSearchInput('')}
                        >
                          <ClearRoundedIcon fontSize="small" />
                        </IconButton>
                      </InputAdornment>
                    ) : null,
                  },
                }}
              />

              <FormControl size="small" sx={{ minWidth: 165 }}>
                <InputLabel id="filter-status-label">Status</InputLabel>
                <Select
                  labelId="filter-status-label"
                  id="filter-status"
                  label="Status"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="">All statuses</MenuItem>
                  {LEAD_STATUS_OPTIONS.map((option) => (
                    <MenuItem key={option.value} value={option.value}>
                      {option.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 135 }}>
                <InputLabel id="filter-priority-label">Priority</InputLabel>
                <Select
                  labelId="filter-priority-label"
                  id="filter-priority"
                  label="Priority"
                  value={priorityFilter}
                  onChange={(e) => {
                    setPriorityFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="">All priorities</MenuItem>
                  {LEAD_PRIORITY_OPTIONS.map((option) => (
                    <MenuItem key={option.value} value={option.value}>
                      {option.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 150 }}>
                <InputLabel id="filter-source-label">Source</InputLabel>
                <Select
                  labelId="filter-source-label"
                  id="filter-source"
                  label="Source"
                  value={sourceFilter}
                  onChange={(e) => {
                    setSourceFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="">All sources</MenuItem>
                  {LEAD_SOURCE_OPTIONS.map((option) => (
                    <MenuItem key={option.value} value={option.value}>
                      {option.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              {canReadUsers && (
                <FormControl size="small" sx={{ minWidth: 170 }} disabled={onlyMyAssigned}>
                  <InputLabel id="filter-assignee-label">Assigned To</InputLabel>
                  <Select
                    labelId="filter-assignee-label"
                    id="filter-assignee"
                    label="Assigned To"
                    value={assignedToFilter}
                    onChange={(e) => {
                      setAssignedToFilter(e.target.value);
                      setPage(1);
                    }}
                  >
                    <MenuItem value="">Anyone</MenuItem>
                    {users.map((account) => (
                      <MenuItem key={account.id} value={account.id}>
                        {account.full_name}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}

              <FormControl size="small" sx={{ minWidth: 140 }}>
                <InputLabel id="filter-archive-label">Visibility</InputLabel>
                <Select
                  labelId="filter-archive-label"
                  id="filter-archive"
                  label="Visibility"
                  value={archivedMode}
                  onChange={(e) => {
                    setArchivedMode(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="active">Active leads</MenuItem>
                  <MenuItem value="archived">Archived only</MenuItem>
                  <MenuItem value="all">Active & Archived</MenuItem>
                </Select>
              </FormControl>
            </Stack>

            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              justifyContent="space-between"
              alignItems={{ xs: 'flex-start', sm: 'center' }}
              spacing={1}
            >
              <Stack direction="row" spacing={2} alignItems="center">
                <FormControlLabel
                  control={
                    <Switch
                      size="small"
                      checked={onlyMyAssigned}
                      onChange={(e) => {
                        setOnlyMyAssigned(e.target.checked);
                        setPage(1);
                      }}
                    />
                  }
                  label={
                    <Typography variant="caption" fontWeight={500} color="text.secondary">
                      Assigned to me
                    </Typography>
                  }
                />
                <Typography variant="caption" color="text.secondary">
                  {totalRows} {totalRows === 1 ? 'lead' : 'leads'} found · Ordered by
                  newest first
                </Typography>
              </Stack>

              {hasActiveFilters && (
                <Button size="small" onClick={handleResetFilters}>
                  Clear filters
                </Button>
              )}
            </Stack>
          </Stack>
        </SectionCard>

        {/* Leads DataGrid */}
        <SectionCard contentSx={{ p: 0 }}>
          {leadsQuery.isLoading ? (
            <Box p={3}>
              <LoadingState message="Loading leads..." />
            </Box>
          ) : leadsQuery.isError ? (
            <Box p={3}>
              <ErrorState
                title="Unable to load leads"
                message={extractApiErrorMessage(leadsQuery.error)}
                onRetry={() => leadsQuery.refetch()}
              />
            </Box>
          ) : leads.length === 0 ? (
            <Box p={3}>
              <EmptyState
                icon={TrackChangesOutlinedIcon}
                title={
                  hasActiveFilters
                    ? 'No leads match your filters'
                    : 'No leads in this workspace yet'
                }
                description={
                  hasActiveFilters
                    ? 'Try adjusting or clearing your search and status filters.'
                    : 'Create your first lead to start tracking qualification, ownership, and client outreach.'
                }
                action={
                  hasActiveFilters ? (
                    <Button variant="outlined" onClick={handleResetFilters}>
                      Reset Filters
                    </Button>
                  ) : canCreateLead ? (
                    <Button
                      variant="contained"
                      startIcon={<AddRoundedIcon />}
                      onClick={() => {
                        setEditingLead(null);
                        setFormOpen(true);
                      }}
                    >
                      Create Lead
                    </Button>
                  ) : null
                }
              />
            </Box>
          ) : (
            <Box sx={{ width: '100%' }}>
              <DataGrid
                rows={leads}
                columns={columns}
                rowCount={totalRows}
                loading={leadsQuery.isFetching}
                paginationMode="server"
                paginationModel={{
                  page: Math.max(0, page - 1),
                  pageSize,
                }}
                onPaginationModelChange={(model) => {
                  if (model.pageSize !== pageSize) {
                    setPageSize(model.pageSize);
                    setPage(1);
                  } else {
                    setPage(model.page + 1);
                  }
                }}
                pageSizeOptions={[10, 20, 50, 100]}
                rowHeight={56}
                autoHeight
                disableColumnMenu
                disableColumnSorting
                disableRowSelectionOnClick
                disableVirtualization={Boolean(import.meta.env.VITEST)}
                sx={{
                  border: 0,
                  '& .MuiDataGrid-columnHeaders': {
                    bgcolor: brandColors.workspaceBg,
                    borderBottom: `1px solid ${brandColors.borderSubtle}`,
                  },
                  '& .MuiDataGrid-columnHeaderTitle': {
                    fontWeight: 700,
                    fontSize: '0.8125rem',
                    color: brandColors.textSecondary,
                  },
                  '& .MuiDataGrid-cell': {
                    borderColor: brandColors.borderSubtle,
                    display: 'flex',
                    alignItems: 'center',
                  },
                  '& .MuiDataGrid-row:hover': {
                    bgcolor: 'rgba(229, 221, 237, 0.28)',
                  },
                  '& .MuiDataGrid-footerContainer': {
                    borderTop: `1px solid ${brandColors.borderSubtle}`,
                  },
                }}
              />
            </Box>
          )}
        </SectionCard>
      </Stack>

      <LeadFormDialog
        open={formOpen}
        onClose={() => {
          setFormOpen(false);
          setEditingLead(null);
        }}
        lead={editingLead}
        references={references}
        onSuccess={handleMutationSuccess}
      />

      <LeadStatusDialog
        open={Boolean(statusLead)}
        onClose={() => setStatusLead(null)}
        lead={statusLead}
        onSuccess={handleMutationSuccess}
      />

      <LeadAssignDialog
        open={Boolean(assignLead)}
        onClose={() => setAssignLead(null)}
        lead={assignLead}
        references={references}
        onSuccess={handleMutationSuccess}
      />

      <LeadArchiveDialog
        open={Boolean(archiveLead)}
        onClose={() => setArchiveLead(null)}
        lead={archiveLead}
        onSuccess={handleMutationSuccess}
      />

      <Snackbar
        open={Boolean(feedback)}
        autoHideDuration={4000}
        onClose={() => setFeedback(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        {feedback ? (
          <Alert
            severity={feedback.severity}
            onClose={() => setFeedback(null)}
            variant="filled"
          >
            {feedback.message}
          </Alert>
        ) : undefined}
      </Snackbar>
    </Box>
  );
}
