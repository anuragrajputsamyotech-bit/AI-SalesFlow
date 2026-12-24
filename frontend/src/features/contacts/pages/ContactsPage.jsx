import { useEffect, useMemo, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import ClearRoundedIcon from '@mui/icons-material/ClearRounded';
import ContactsOutlinedIcon from '@mui/icons-material/ContactsOutlined';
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
import ContactArchiveDialog from '../components/ContactArchiveDialog';
import ContactFormDialog from '../components/ContactFormDialog';
import { formatDateTime, formatShortId } from '../constants/contactConstants';
import {
  useContactReferenceOptions,
  useContactsListQuery,
} from '../hooks/useContactsQueries';

export default function ContactsPage() {
  const { can, scopeOf } = useAuth();
  const canReadContacts = can(PERMISSIONS.CONTACTS_READ);
  const canCreateContact = can(PERMISSIONS.CONTACTS_CREATE);
  const canUpdateContact = can(PERMISSIONS.CONTACTS_UPDATE);
  const canArchiveContact = can(PERMISSIONS.CONTACTS_ARCHIVE);
  const readScope = scopeOf(PERMISSIONS.CONTACTS_READ);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [companyFilter, setCompanyFilter] = useState('');
  const [primaryFilter, setPrimaryFilter] = useState('');
  const [archivedMode, setArchivedMode] = useState('active');

  const [formOpen, setFormOpen] = useState(false);
  const [editingContact, setEditingContact] = useState(null);
  const [archiveTarget, setArchiveTarget] = useState(null);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const isPrimaryParam =
    primaryFilter === 'primary'
      ? true
      : primaryFilter === 'secondary'
        ? false
        : undefined;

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
      company_id: companyFilter || undefined,
      is_primary: isPrimaryParam,
      is_archived: isArchivedParam,
    }),
    [
      page,
      pageSize,
      debouncedSearch,
      companyFilter,
      isPrimaryParam,
      isArchivedParam,
    ]
  );

  const contactsQuery = useContactsListQuery(queryFilters, {
    enabled: canReadContacts,
  });
  const references = useContactReferenceOptions();
  const { companies, companyMap, canReadCompanies } = references;

  const hasActiveFilters = Boolean(
    debouncedSearch ||
      companyFilter ||
      primaryFilter ||
      archivedMode !== 'active'
  );

  const handleResetFilters = () => {
    setSearchInput('');
    setDebouncedSearch('');
    setCompanyFilter('');
    setPrimaryFilter('');
    setArchivedMode('active');
    setPage(1);
  };

  const handleMutationSuccess = (_, message) => {
    setFeedback({ severity: 'success', message });
  };

  const columns = useMemo(
    () => [
      {
        field: 'full_name',
        headerName: 'Contact',
        minWidth: 210,
        flex: 1.2,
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
              to={`/contacts/${row.id}`}
              variant="body2"
              fontWeight={600}
              noWrap
              sx={{
                color: brandColors.deepPlum,
                textDecoration: 'none',
                '&:hover': { textDecoration: 'underline' },
              }}
            >
              {row.full_name}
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
        minWidth: 180,
        flex: 1,
        sortable: false,
        renderCell: ({ value }) => {
          if (!value) {
            return (
              <Typography variant="body2" color="text.secondary">
                Standalone
              </Typography>
            );
          }
          const company = companyMap.get(value);
          return company ? (
            <Typography
              component={RouterLink}
              to={`/companies/${company.id}`}
              variant="body2"
              noWrap
              sx={{
                color: brandColors.deepPlum,
                textDecoration: 'none',
                '&:hover': { textDecoration: 'underline' },
              }}
            >
              {company.name}
            </Typography>
          ) : (
            <Typography variant="body2" noWrap>
              Company {formatShortId(value)}
            </Typography>
          );
        },
      },
      {
        field: 'job_title',
        headerName: 'Job Title',
        minWidth: 160,
        flex: 0.9,
        sortable: false,
        valueFormatter: (value) => value || '—',
      },
      {
        field: 'email',
        headerName: 'Email',
        minWidth: 200,
        flex: 1.1,
        sortable: false,
        valueFormatter: (value) => value || '—',
      },
      {
        field: 'phone',
        headerName: 'Phone',
        minWidth: 145,
        sortable: false,
        valueFormatter: (value) => value || '—',
      },
      {
        field: 'is_primary',
        headerName: 'Primary',
        minWidth: 110,
        sortable: false,
        renderCell: ({ value }) =>
          value ? (
            <Chip
              label="Primary"
              size="small"
              sx={{
                bgcolor: brandColors.lightLavender,
                color: brandColors.deepPlum,
                fontWeight: 600,
              }}
            />
          ) : (
            <Typography variant="body2" color="text.secondary">
              —
            </Typography>
          ),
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
            <Tooltip title="View contact details">
              <IconButton
                component={RouterLink}
                to={`/contacts/${row.id}`}
                size="small"
                aria-label={`View ${row.full_name}`}
              >
                <VisibilityOutlinedIcon fontSize="small" />
              </IconButton>
            </Tooltip>

            {canUpdateContact && !row.is_archived && (
              <Tooltip title="Edit contact">
                <IconButton
                  size="small"
                  aria-label={`Edit ${row.full_name}`}
                  onClick={() => {
                    setEditingContact(row);
                    setFormOpen(true);
                  }}
                >
                  <EditOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}

            {canArchiveContact && !row.is_archived && (
              <Tooltip title="Archive contact">
                <IconButton
                  size="small"
                  color="error"
                  aria-label={`Archive ${row.full_name}`}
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
    [companyMap, canUpdateContact, canArchiveContact]
  );

  if (!canReadContacts) {
    return (
      <Box>
        <PageHeader
          title="Contacts"
          breadcrumbs={[
            { label: 'Dashboard', to: '/dashboard' },
            { label: 'Contacts' },
          ]}
        />
        <SectionCard>
          <EmptyState
            icon={LockOutlinedIcon}
            title="Access Restricted"
            description="Your current permissions do not include contacts:read access."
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

  const contacts = contactsQuery.data?.items || [];
  const totalRows = contactsQuery.data?.total ?? 0;

  return (
    <Box>
      <PageHeader
        title="Contacts"
        subtitle="Manage client decision-makers, company associations, and primary account contacts."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Contacts' },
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
              onClick={() => contactsQuery.refetch()}
              disabled={contactsQuery.isFetching}
            >
              Refresh
            </Button>

            {canCreateContact && (
              <Button
                variant="contained"
                startIcon={<AddRoundedIcon />}
                onClick={() => {
                  setEditingContact(null);
                  setFormOpen(true);
                }}
              >
                Create Contact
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
                id="contacts-search-input"
                size="small"
                placeholder="Search by name, email, phone, or job title..."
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

              {canReadCompanies && (
                <FormControl size="small" sx={{ minWidth: 190 }}>
                  <InputLabel id="filter-contact-company-label">Company</InputLabel>
                  <Select
                    labelId="filter-contact-company-label"
                    id="filter-contact-company"
                    label="Company"
                    value={companyFilter}
                    onChange={(e) => {
                      setCompanyFilter(e.target.value);
                      setPage(1);
                    }}
                  >
                    <MenuItem value="">All companies</MenuItem>
                    {companies.map((company) => (
                      <MenuItem key={company.id} value={company.id}>
                        {company.name}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}

              <FormControl size="small" sx={{ minWidth: 160 }}>
                <InputLabel id="filter-contact-primary-label">Primary Role</InputLabel>
                <Select
                  labelId="filter-contact-primary-label"
                  id="filter-contact-primary"
                  label="Primary Role"
                  value={primaryFilter}
                  onChange={(e) => {
                    setPrimaryFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="">All contacts</MenuItem>
                  <MenuItem value="primary">Primary only</MenuItem>
                  <MenuItem value="secondary">Non-primary</MenuItem>
                </Select>
              </FormControl>

              <FormControl size="small" sx={{ minWidth: 145 }}>
                <InputLabel id="filter-contact-archive-label">Visibility</InputLabel>
                <Select
                  labelId="filter-contact-archive-label"
                  id="filter-contact-archive"
                  label="Visibility"
                  value={archivedMode}
                  onChange={(e) => {
                    setArchivedMode(e.target.value);
                    setPage(1);
                  }}
                >
                  <MenuItem value="active">Active contacts</MenuItem>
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
                {totalRows} {totalRows === 1 ? 'contact' : 'contacts'} found · Ordered by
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
          {contactsQuery.isLoading ? (
            <Box p={3}>
              <LoadingState message="Loading contacts..." />
            </Box>
          ) : contactsQuery.isError ? (
            <Box p={3}>
              <ErrorState
                title="Unable to load contacts"
                message={extractApiErrorMessage(contactsQuery.error)}
                onRetry={() => contactsQuery.refetch()}
              />
            </Box>
          ) : contacts.length === 0 ? (
            <Box p={3}>
              <EmptyState
                icon={ContactsOutlinedIcon}
                title={
                  hasActiveFilters
                    ? 'No contacts match your filters'
                    : 'No contacts in this workspace yet'
                }
                description={
                  hasActiveFilters
                    ? 'Try adjusting or clearing your search and filter criteria.'
                    : 'Create your first contact to capture stakeholders and primary account contacts.'
                }
                action={
                  hasActiveFilters ? (
                    <Button variant="outlined" onClick={handleResetFilters}>
                      Reset Filters
                    </Button>
                  ) : canCreateContact ? (
                    <Button
                      variant="contained"
                      startIcon={<AddRoundedIcon />}
                      onClick={() => {
                        setEditingContact(null);
                        setFormOpen(true);
                      }}
                    >
                      Create Contact
                    </Button>
                  ) : null
                }
              />
            </Box>
          ) : (
            <Box sx={{ width: '100%' }}>
              <DataGrid
                rows={contacts}
                columns={columns}
                rowCount={totalRows}
                loading={contactsQuery.isFetching}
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

      <ContactFormDialog
        open={formOpen}
        onClose={() => {
          setFormOpen(false);
          setEditingContact(null);
        }}
        contact={editingContact}
        references={references}
        onSuccess={handleMutationSuccess}
      />

      <ContactArchiveDialog
        open={Boolean(archiveTarget)}
        onClose={() => setArchiveTarget(null)}
        contact={archiveTarget}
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
