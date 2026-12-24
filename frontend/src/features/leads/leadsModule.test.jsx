import { MemoryRouter } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '../../app/App';
import AppRouter from '../../app/router';
import { createAppStore } from '../../app/store';
import * as leadsApi from './api/leadsApi';

vi.mock('./api/leadsApi', () => ({
  fetchLeads: vi.fn(),
  fetchLeadById: vi.fn(),
  createLead: vi.fn(),
  updateLead: vi.fn(),
  archiveLead: vi.fn(),
  assignLead: vi.fn(),
  transitionLeadStatus: vi.fn(),
  fetchLeadActivities: vi.fn(),
  createLeadActivity: vi.fn(),
  fetchCompanyOptions: vi.fn(),
  fetchCompanyById: vi.fn(),
  fetchContactOptions: vi.fn(),
  fetchContactById: vi.fn(),
  fetchUserOptions: vi.fn(),
}));

const ADMIN_USER = {
  id: '11111111-1111-4111-8111-111111111111',
  full_name: 'Admin User',
  email: 'admin@aisalesflow.local',
  role: 'admin',
};

const MANAGER_USER = {
  id: '22222222-2222-4222-8222-222222222222',
  full_name: 'Manager User',
  email: 'manager@aisalesflow.local',
  role: 'sales_manager',
};

const EXEC_USER = {
  id: '33333333-3333-4333-8333-333333333333',
  full_name: 'Exec User',
  email: 'exec@aisalesflow.local',
  role: 'sales_executive',
};

const SAMPLE_COMPANY = {
  id: 'aaaa1111-1111-4111-8111-111111111111',
  name: 'Acme Cloud Corp',
  domain: 'acmecloud.io',
  industry: 'SaaS',
  is_archived: false,
};

const SAMPLE_CONTACT = {
  id: 'bbbb1111-1111-4111-8111-111111111111',
  company_id: SAMPLE_COMPANY.id,
  full_name: 'Priya Sharma',
  email: 'priya@acmecloud.io',
  phone: '+1-555-0100',
  job_title: 'VP Engineering',
  is_primary: true,
  is_archived: false,
};

const SAMPLE_LEAD = {
  id: 'cccc1111-1111-4111-8111-111111111111',
  title: 'AI Support Portal Redesign',
  description: 'Modernize enterprise support portal with RAG search.',
  company_id: SAMPLE_COMPANY.id,
  primary_contact_id: SAMPLE_CONTACT.id,
  status: 'qualified',
  priority: 'high',
  source: 'referral',
  estimated_budget: '45000.00',
  currency: 'USD',
  assigned_to_id: EXEC_USER.id,
  created_by_id: ADMIN_USER.id,
  last_activity_at: '2026-12-20T10:30:00Z',
  next_follow_up_at: '2026-12-30T15:00:00Z',
  close_reason: null,
  closed_at: null,
  is_archived: false,
  created_at: '2026-12-18T09:00:00Z',
  updated_at: '2026-12-20T10:30:00Z',
};

function renderLeadsRoute({ initialEntries = ['/leads'], user = ADMIN_USER } = {}) {
  const testStore = createAppStore({
    auth: {
      user,
      accessToken: 'test-token',
      refreshToken: 'test-refresh',
      expiresAt: Date.now() + 900_000,
      status: 'authenticated',
      initialized: true,
      error: null,
      sessionMessage: null,
    },
  });

  const testQueryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  render(
    <AppProviders
      appStore={testStore}
      appQueryClient={testQueryClient}
      enableSessionBootstrap={false}
    >
      <MemoryRouter initialEntries={initialEntries}>
        <AppRouter />
      </MemoryRouter>
    </AppProviders>
  );

  return { testStore, testQueryClient };
}

describe('Leads Management Module', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    leadsApi.fetchCompanyOptions.mockResolvedValue({
      items: [SAMPLE_COMPANY],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    leadsApi.fetchContactOptions.mockResolvedValue({
      items: [SAMPLE_CONTACT],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    leadsApi.fetchUserOptions.mockResolvedValue({
      items: [
        { ...ADMIN_USER, is_active: true },
        { ...MANAGER_USER, is_active: true },
        { ...EXEC_USER, is_active: true },
        {
          id: '44444444-4444-4444-8444-444444444444',
          full_name: 'Inactive User',
          email: 'inactive@aisalesflow.local',
          role: 'sales_executive',
          is_active: false,
        },
      ],
      total: 4,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
  });

  it('renders loading, empty, error, and populated DataGrid states on /leads', async () => {
    let resolveLeads;
    leadsApi.fetchLeads.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveLeads = resolve;
        })
    );

    renderLeadsRoute();
    expect(screen.getByText(/loading leads\.\.\./i)).toBeInTheDocument();

    resolveLeads({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    expect(
      await screen.findByText(/no leads in this workspace yet/i)
    ).toBeInTheDocument();

    leadsApi.fetchLeads.mockRejectedValueOnce({
      response: { status: 500, data: { detail: 'Database temporarily unavailable.' } },
    });

    await userEvent.click(screen.getByRole('button', { name: /refresh/i }));
    expect(await screen.findByText(/database temporarily unavailable/i)).toBeInTheDocument();

    leadsApi.fetchLeads.mockResolvedValueOnce({
      items: [SAMPLE_LEAD],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    await userEvent.click(screen.getByRole('button', { name: /retry/i }));

    expect(
      await screen.findByRole('link', { name: SAMPLE_LEAD.title })
    ).toBeInTheDocument();
    expect(screen.getByText('Acme Cloud Corp')).toBeInTheDocument();
    expect(screen.getByText('Priya Sharma')).toBeInTheDocument();
    expect(screen.getByText('Exec User')).toBeInTheDocument();
    expect(screen.getByText('$45,000.00')).toBeInTheDocument();
  }, 15000);

  it('supports search, status filtering, and server-side pagination', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeads.mockResolvedValue({
      items: [SAMPLE_LEAD],
      total: 25,
      page: 1,
      page_size: 20,
      total_pages: 2,
    });

    renderLeadsRoute();
    await screen.findByRole('link', { name: SAMPLE_LEAD.title });

    // Server-side pagination next page
    await user.click(screen.getByRole('button', { name: /go to next page/i }));
    await waitFor(() => {
      expect(leadsApi.fetchLeads).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 2, page_size: 20, is_archived: false })
      );
    });

    // Status filter resets to page 1
    await user.click(screen.getByLabelText(/^status$/i));
    await user.click(screen.getByRole('option', { name: /^qualified$/i }));
    await waitFor(() => {
      expect(leadsApi.fetchLeads).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, status: 'qualified' })
      );
    });

    // Search input (debounced)
    fireEvent.change(
      screen.getByPlaceholderText(/search leads by title or description/i),
      { target: { value: 'Support Portal' } }
    );
    await waitFor(
      () => {
        expect(leadsApi.fetchLeads).toHaveBeenLastCalledWith(
          expect.objectContaining({ search: 'Support Portal', page: 1 })
        );
      },
      { timeout: 1500 }
    );
  }, 15000);

  it('validates and creates a lead with Formik + Yup and surfaces API conflicts', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeads.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderLeadsRoute();
    await screen.findByText(/no leads in this workspace yet/i);

    await user.click(screen.getAllByRole('button', { name: /create lead/i })[0]);

    const dialog = await screen.findByRole('dialog', { name: /create new lead/i });
    await user.click(within(dialog).getByRole('button', { name: /^create lead$/i }));

    expect(await within(dialog).findByText('Lead title is required.')).toBeInTheDocument();
    expect(leadsApi.createLead).not.toHaveBeenCalled();

    // Selecting lost status enforces close reason
    await user.click(within(dialog).getByLabelText(/initial status/i));
    await user.click(screen.getByRole('option', { name: /^lost$/i }));
    fireEvent.change(within(dialog).getByLabelText(/lead title/i), {
      target: { value: 'Lost Opportunity' },
    });
    await user.click(within(dialog).getByRole('button', { name: /^create lead$/i }));

    expect(
      await within(dialog).findByText(
        'Close reason is required when creating a lost or disqualified lead.'
      )
    ).toBeInTheDocument();

    // Switch back to New and submit valid lead, first testing 409 error
    await user.click(within(dialog).getByLabelText(/initial status/i));
    await user.click(screen.getByRole('option', { name: /^new$/i }));

    leadsApi.createLead.mockRejectedValueOnce({
      response: {
        status: 409,
        data: { detail: 'Lead company_id must match the primary contact\'s company.' },
      },
    });

    await user.click(within(dialog).getByRole('button', { name: /^create lead$/i }));
    expect(
      await within(dialog).findByText(/must match the primary contact/i)
    ).toBeInTheDocument();

    leadsApi.createLead.mockResolvedValueOnce({ ...SAMPLE_LEAD, title: 'Lost Opportunity' });
    await user.click(within(dialog).getByRole('button', { name: /^create lead$/i }));

    await waitFor(() => {
      expect(leadsApi.createLead).toHaveBeenLastCalledWith(
        expect.objectContaining({
          title: 'Lost Opportunity',
          status: 'new',
          priority: 'medium',
          source: 'other',
          currency: 'USD',
        }),
        expect.anything()
      );
    });
  }, 15000);

  it('edits only changed metadata fields via LeadUpdateRequest schema', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeads.mockResolvedValue({
      items: [SAMPLE_LEAD],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    leadsApi.updateLead.mockResolvedValueOnce({
      ...SAMPLE_LEAD,
      title: 'AI Support Portal v2',
    });

    renderLeadsRoute();
    await screen.findByRole('link', { name: SAMPLE_LEAD.title });

    await user.click(screen.getByRole('button', { name: `Edit ${SAMPLE_LEAD.title}` }));
    const dialog = await screen.findByRole('dialog', { name: /edit lead details/i });

    // Status & assignment controls must not appear in Edit modal
    expect(within(dialog).queryByLabelText(/initial status/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/assigned employee/i)).not.toBeInTheDocument();

    const titleInput = within(dialog).getByLabelText(/lead title/i);
    fireEvent.change(titleInput, { target: { value: 'AI Support Portal v2' } });

    await user.click(within(dialog).getByRole('button', { name: /save changes/i }));

    await waitFor(() => {
      expect(leadsApi.updateLead).toHaveBeenCalledWith(
        {
          leadId: SAMPLE_LEAD.id,
          payload: { title: 'AI Support Portal v2' },
        },
        expect.anything()
      );
    });
  }, 15000);

  it('renders LeadDetailsPage, status transitions (reopen), and assignment with active eligible users', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeadById.mockResolvedValue({
      ...SAMPLE_LEAD,
      status: 'lost',
      close_reason: 'No budget',
    });
    leadsApi.fetchLeadActivities.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderLeadsRoute({ initialEntries: [`/leads/${SAMPLE_LEAD.id}`] });

    expect(
      await screen.findByRole('heading', { name: SAMPLE_LEAD.title })
    ).toBeInTheDocument();

    // Reopening lost lead offers only Researching and Qualified
    await user.click(screen.getByRole('button', { name: /update status/i }));
    const statusDialog = await screen.findByRole('dialog', {
      name: /update lead status/i,
    });
    expect(within(statusDialog).getByText(/can only be reopened/i)).toBeInTheDocument();
    await user.click(within(statusDialog).getByLabelText(/next pipeline status/i));
    expect(screen.getByRole('option', { name: /^researching$/i })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /^qualified$/i })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: /^won$/i })).not.toBeInTheDocument();

    leadsApi.transitionLeadStatus.mockResolvedValueOnce({
      ...SAMPLE_LEAD,
      status: 'qualified',
      close_reason: null,
      closed_at: null,
    });
    await user.click(screen.getByRole('option', { name: /^qualified$/i }));
    await user.click(within(statusDialog).getByRole('button', { name: /confirm transition/i }));

    await waitFor(() => {
      expect(leadsApi.transitionLeadStatus).toHaveBeenCalledWith(
        {
          leadId: SAMPLE_LEAD.id,
          status: 'qualified',
          close_reason: null,
        },
        expect.anything()
      );
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    // Assignment dialog excludes inactive users
    await user.click(await screen.findByRole('button', { name: /^assign$/i }));
    const assignDialog = await screen.findByRole('dialog', { name: /assign lead owner/i });
    await user.click(within(assignDialog).getByLabelText(/select lead owner/i));
    expect(screen.getByRole('option', { name: /manager user/i })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: /inactive user/i })).not.toBeInTheDocument();

    leadsApi.assignLead.mockResolvedValueOnce({
      ...SAMPLE_LEAD,
      assigned_to_id: MANAGER_USER.id,
    });
    await user.click(screen.getByRole('option', { name: /manager user/i }));
    await user.click(within(assignDialog).getByRole('button', { name: /save assignee/i }));

    await waitFor(() => {
      expect(leadsApi.assignLead).toHaveBeenCalledWith(
        {
          leadId: SAMPLE_LEAD.id,
          assigned_to_id: MANAGER_USER.id,
        },
        expect.anything()
      );
    });
  }, 20000);

  it('renders append-only activity timeline and logs new manual activities', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeadById.mockResolvedValue(SAMPLE_LEAD);
    leadsApi.fetchLeadActivities.mockResolvedValue({
      items: [
        {
          id: 'dddd1111-1111-4111-8111-111111111111',
          lead_id: SAMPLE_LEAD.id,
          actor_id: ADMIN_USER.id,
          activity_type: 'note',
          summary: 'Initial discovery notes',
          details: 'Client needs React + FastAPI integration.',
          metadata_json: null,
          occurred_at: '2026-12-20T10:30:00Z',
          created_at: '2026-12-20T10:30:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    renderLeadsRoute({ initialEntries: [`/leads/${SAMPLE_LEAD.id}`] });

    expect(await screen.findByText('Initial discovery notes')).toBeInTheDocument();
    expect(screen.getByText('Client needs React + FastAPI integration.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /delete activity/i })).not.toBeInTheDocument();

    leadsApi.createLeadActivity.mockResolvedValueOnce({
      id: 'eeee1111-1111-4111-8111-111111111111',
      lead_id: SAMPLE_LEAD.id,
      actor_id: ADMIN_USER.id,
      activity_type: 'call',
      summary: 'Follow-up call scheduled',
      details: 'Confirmed scope timeline.',
      metadata_json: null,
      occurred_at: '2026-12-21T12:00:00Z',
      created_at: '2026-12-21T12:00:00Z',
    });

    fireEvent.change(screen.getByLabelText(/summary/i), {
      target: { value: 'Follow-up call scheduled' },
    });
    await user.click(screen.getByRole('button', { name: /log activity/i }));

    await waitFor(() => {
      expect(leadsApi.createLeadActivity).toHaveBeenCalledWith(
        {
          leadId: SAMPLE_LEAD.id,
          payload: expect.objectContaining({
            activity_type: 'note',
            summary: 'Follow-up call scheduled',
          }),
        },
        expect.anything()
      );
    });
  }, 15000);

  it('handles inaccessible/404 leads on detail view and respects role permissions cleanly', async () => {
    leadsApi.fetchLeadById.mockRejectedValueOnce({
      response: { status: 404, data: { detail: 'Lead not found.' } },
    });

    renderLeadsRoute({
      initialEntries: [`/leads/${SAMPLE_LEAD.id}`],
      user: EXEC_USER,
    });

    expect((await screen.findAllByText(/lead not found/i)).length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: /back to leads/i })).toBeInTheDocument();
    expect(leadsApi.fetchUserOptions).not.toHaveBeenCalled();
  });

  it('hides unauthorized Assign and Archive actions for sales_executive and blocks users lacking leads:read', async () => {
    leadsApi.fetchLeads.mockResolvedValue({
      items: [SAMPLE_LEAD],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    renderLeadsRoute({ initialEntries: ['/leads'], user: EXEC_USER });
    await screen.findByRole('link', { name: SAMPLE_LEAD.title });

    expect(screen.getByText(/visibility: own records/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: `Assign ${SAMPLE_LEAD.title}` })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: `Archive ${SAMPLE_LEAD.title}` })
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: `Edit ${SAMPLE_LEAD.title}` })
    ).toBeInTheDocument();

    // User without leads:read is blocked on /leads
    renderLeadsRoute({
      initialEntries: ['/leads'],
      user: {
        id: '99999999-9999-4999-8999-999999999999',
        full_name: 'Viewer Without Leads',
        email: 'noleads@aisalesflow.local',
        role: 'custom',
        permissions: ['companies:read'],
      },
    });
    expect(await screen.findByText(/access restricted/i)).toBeInTheDocument();
  });

  it('does not call /users when sales_manager assigns a lead', async () => {
    const user = userEvent.setup();
    leadsApi.fetchLeads.mockResolvedValue({
      items: [SAMPLE_LEAD],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    renderLeadsRoute({ initialEntries: ['/leads'], user: MANAGER_USER });
    await screen.findByRole('link', { name: SAMPLE_LEAD.title });

    expect(leadsApi.fetchUserOptions).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: `Assign ${SAMPLE_LEAD.title}` }));

    const assignDialog = await screen.findByRole('dialog', { name: /assign lead owner/i });
    expect(
      within(assignDialog).getByText(/employee directory lookup requires administrator/i)
    ).toBeInTheDocument();
    expect(
      within(assignDialog).getByRole('button', { name: /assign to me/i })
    ).toBeInTheDocument();
  }, 15000);
});
