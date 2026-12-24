import { useEffect, useMemo, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import ClearRoundedIcon from '@mui/icons-material/ClearRounded';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import RefreshRoundedIcon from '@mui/icons-material/RefreshRounded';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import VisibilityOutlinedIcon from '@mui/icons-material/VisibilityOutlined';
import {
  Alert,
  Box,
  Button,
  Chip,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  MenuItem,
  Select,
  Snackbar,
  Stack,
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
import CompanyArchiveDialog from '../components/CompanyArchiveDialog';
import CompanyFormDialog from '../components/CompanyFormDialog';
import CompanySizeChip from '../components/CompanySizeChip';
import {
  COMPANY_SIZE_OPTIONS,
  formatDateTime,
} from '../constants/companyConstants';
import { useCompaniesListQuery } from '../hooks/useCompaniesQueries';

export default function CompaniesPage() {
  const { can, scopeOf } = useAuth();
  const canReadCompanies = can(PERMISSIONS.COMPANIES_READ);
  const canCreateCompany = can(PERMISSIONS.COMPANIES_CREATE);
  const canUpdateCompany = can(PERMISSIONS.COMPANIES_UPDATE);
  const canArchiveCompany = can(PERMISSIONS.COMPANIES_ARCHIVE);
  const readScope = scopeOf(PERMISSIONS.COMPANIES_READ);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [sizeFilter, setSizeFilter] = useState('');
  const [industryInput, setIndustryInput] = useState('');
  const [debouncedIndustry, setDebouncedIndustry] = useState('');
  const [countryInput, setCountryInput] = useState('');
  const [debouncedCountry, setDebouncedCountry] = useState('');
  const [archivedMode, setArchivedMode] = useState('active');

  const [formOpen, setFormOpen] = useState(false);
  const [editingCompany, setEditingCompany] = useState(null);
  const [archiveTarget, setArchiveTarget] = useState(null);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setDebouncedIndustry(industryInput.trim());
      setDebouncedCountry(countryInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput, industryInput, countryInput]);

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
      company_size: sizeFilter || undefined,
      industry: debouncedIndustry || undefined,
      country: debouncedCountry || undefined,
      is_archived: isArchivedParam,
    }),
    [
      page,
      pageSize,
      debouncedSearch,
      sizeFilter,
      debouncedIndustry,
      debouncedCountry,
      isArchivedParam,
    ]
  );

  const companiesQuery = useCompaniesListQuery(queryFilters, {
    enabled: canReadCompanies,
  });

  const hasActiveFilters = Boolean(
    debouncedSearch ||
      sizeFilter ||
      debouncedIndustry ||
      debouncedCountry ||
      archivedMode !== 'active'
  );

  const handleResetFilters = () => {
    setSearchInput('');
    setDebouncedSearch('');
    setSizeFilter('');
    setIndustryInput('');
    setDebouncedIndustry('');
    setCountryInput('');
    setDebouncedCountry('');
    setArchivedMode('active');
    setPage(1);
  };

  const handleMutationSuccess = (_, message) => {
    setFeedback({ severity: 'success', message });
  };

  const columns = useMemo(
    () => [
      {
        field: 'name',
        headerName: 'Company',
        minWidth: 220,
        flex: 1.3,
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
              to={`/companies/${row.id}`}
              variant="body2"
              fontWeight={600}
              noWrap
              sx={{
                color: brandColors.deepPlum,
                textDecoration: 'none',
                '&:hover': { textDecoration: 'underline' },
              }}
            >
              {row.name}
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
        field: 'domain',
        headerName: 'Domain',
        minWidth: 160,
        flex: 0.9,
        sortable: false,
        valueFormatter: (value) => value || '—',
      },
      {
        field: 'industry',
        headerName: 'Industry',
        minWidth: 150,
        flex: 0.9,
        sortable: false,
        valueFormatter: (value) => value || '—',
      },
      {
        field: 'company_size',
        headerName: 'Size',
        minWidth: 120,
        sortable: false,
        renderCell: ({ value }) =>
          value ? (
            <CompanySizeChip companySize={value} />
          ) : (
            <Typography variant="body2" color="text.secondary">
              —
            </Typography>
          ),
      },
      {
        field: 'city',
        headerName: 'Location',
        minWidth: 160,
        flex: 0.9,
        sortable: false,
        renderCell: ({ row }) => {
          const parts = [row.city, row.country].filter(Boolean);
          return (
            <Typography variant="body2" noWrap color={parts.length ? 'text.primary' : 'text.secondary'}>
              {parts.length ? parts.join(', ') : '—'}
            </Typography>
          );
        },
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
        minWidth: 135,
        align: 'right',
        headerAlign: 'right',
        sortable: false,
        filterable: false,
        renderCell: ({ row }) => (
          <Stack
            direction="row"
            spacing={0.25}
            alignItems="center"
            justifyContent="flex-end"
            sx={{ width: '100%', height: '100%' }}
          >
            <Tooltip title="View company details">
              <IconButton
                component={RouterLink}
                to={`/companies/${row.id}`}
                size="small"
                aria-label={`View ${row.name}`}
              >
                <VisibilityOutlinedIcon fontSize="small" />
              </IconButton>
            </Tooltip>

            {canUpdateCompany && !row.is_archived && (
              <Tooltip title="Edit company">
                <IconButton
                  size="small"
                  aria-label={`Edit ${row.name}`}
                  onClick={() => {
                    setEditingCompany(row);
                    setFormOpen(true);
                  }}
                >
                  <EditOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}

            {canArchiveCompany && !row.is_archived && (
              <Tooltip title="Archive company">
                <IconButton
                  size="small"
                  color="error"
                  aria-label={`Archive ${row.name}`}
                  onClick={() => setArchiveTarget(row)}
                >
                  <ArchiveOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
          </Stack>
        ),
      },
    ],
    [canUpdateCompany, canArchiveCompany]
  );

  if (!canReadCompanies) {
    return (
      <Box>
        <PageHeader
          title="Companies"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Companies' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include companies:read access."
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

  const companies = companiesQuery.data?.items || [];
  const totalRows = companiesQuery.data?.total ?? 0;

  return (
    <Box>
      <PageHeader
        title="Companies"
        subtitle="Organize client organizations, domains, and account hierarchies."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Companies' },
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
              onClick={() => companiesQuery.refetch()}
              disabled={companiesQuery.isFetching}
            >
              Refresh
            </Button>

            {canCreateCompany && (
              <Button
                variant="contained"
                startIcon={<AddRoundedIcon />}
                onClick={() => {
                  setEditingCompany(null);
                  setFormOpen(true);
                }}
              >
                Create Company
              </Button>
            )}
          </Stack>
        }
      />

      <Stack spacing={2.5}>
        <SectionCard contentSx={{ p: 2.25 }}>
          <Stack spacing={2}>
            <Stack
              direction={{ xs: 'column', lg: 'row' }}
              spacing={1.5}
              alignItems={{ xs: 'stretch', lg: 'center' }}
            >
              <TextField
                id="companies-search-input"
                size="small"
                placeholder="Search by name, domain, industry, or location..."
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

              <FormControl size="small" sx={{ minWidth: 150 }}>
                <InputLabel id="filter-company-size-label">Company Size</InputLabel>
                <Select
                  labelId="filter-company-size-label"
                  id="filter-company-size"
                  label="Company Size"
                  value={sizeFilter}
                  onChange={(e) => {
                    setSizeFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="">All sizes</MenuItem>
                  {COMPANY_SIZE_OPTIONS.map((option) => (
                    <MenuItem key={option.value} value={option.value}>
                      {option.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <TextField
                id="filter-industry"
                size="small"
                label="Industry"
                placeholder="Filter industry"
                value={industryInput}
                onChange={(e) => setIndustryInput(e.target.value)}
                sx={{ minWidth: 150 }}
              />

              <TextField
                id="filter-country"
                size="small"
                label="Country"
                placeholder="Filter country"
                value={countryInput}
                onChange={(e) => setCountryInput(e.target.value)}
                sx={{ minWidth: 150 }}
              />

              <FormControl size="small" sx={{ minWidth: 145 }}>
                <InputLabel id="filter-company-archive-label">Visibility</InputLabel>
                <Select
                  labelId="filter-company-archive-label"
                  id="filter-company-archive"
                  label="Visibility"
                  value={archivedMode}
                  onChange={(e) => {
                    setArchivedMode(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="active">Active companies</MenuItem>
                  <MenuItem value="archived">Archived only</MenuItem>
                  <MenuItem value="all">Active & Archived</MenuItem>
                </Select>
              </FormControl>
            </Stack>

            <Stack
              direction="row"
              justifyContent="space-between"
              alignItems="center"
              spacing={1}
            >
              <Typography variant="caption" color="text.secondary">
                {totalRows} {totalRows === 1 ? 'company' : 'companies'} found · Ordered by
                newest first
              </Typography>
              {hasActiveFilters && (
                <Button size="small" onClick={handleResetFilters}>
                  Clear filters
                </Button>
              )}
            </Stack>
          </Stack>
        </SectionCard>

        <SectionCard contentSx={{ p: 0 }}>
          {companiesQuery.isLoading ? (
            <Box p={3}>
              <LoadingState message="Loading companies..." />
            </Box>
          ) : companiesQuery.isError ? (
            <Box p={3}>
              <ErrorState
                title="Unable to load companies"
                message={extractApiErrorMessage(companiesQuery.error)}
                onRetry={() => companiesQuery.refetch()}
              />
            </Box>
          ) : companies.length === 0 ? (
            <Box p={3}>
              <EmptyState
                icon={BusinessOutlinedIcon}
                title={
                  hasActiveFilters
                    ? 'No companies match your filters'
                    : 'No companies in this workspace yet'
                }
                description={
                  hasActiveFilters
                    ? 'Try adjusting or clearing your search and filter criteria.'
                    : 'Create your first client organization to link contacts and track sales opportunities.'
                }
                action={
                  hasActiveFilters ? (
                    <Button variant="outlined" onClick={handleResetFilters}>
                      Reset Filters
                    </Button>
                  ) : canCreateCompany ? (
                    <Button
                      variant="contained"
                      startIcon={<AddRoundedIcon />}
                      onClick={() => {
                        setEditingCompany(null);
                        setFormOpen(true);
                      }}
                    >
                      Create Company
                    </Button>
                  ) : null
                }
              />
            </Box>
          ) : (
            <Box sx={{ width: '100%' }}>
              <DataGrid
                rows={companies}
                columns={columns}
                rowCount={totalRows}
                loading={companiesQuery.isFetching}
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

      <CompanyFormDialog
        open={formOpen}
        onClose={() => {
          setFormOpen(false);
          setEditingCompany(null);
        }}
        company={editingCompany}
        onSuccess={handleMutationSuccess}
      />

      <CompanyArchiveDialog
        open={Boolean(archiveTarget)}
        onClose={() => setArchiveTarget(null)}
        company={archiveTarget}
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
