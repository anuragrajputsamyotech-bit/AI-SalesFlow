import { MemoryRouter } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '../../app/App';
import AppRouter from '../../app/router';
import { createAppStore } from '../../app/store';
import * as companiesApi from './api/companiesApi';

vi.mock('./api/companiesApi', () => ({
  fetchCompanies: vi.fn(),
  fetchCompanyById: vi.fn(),
  createCompany: vi.fn(),
  updateCompany: vi.fn(),
  archiveCompany: vi.fn(),
  fetchCompanyContacts: vi.fn(),
  fetchCompanyLeads: vi.fn(),
  fetchCompanyUsers: vi.fn(),
}));

const ADMIN_USER = {
  id: '11111111-1111-4111-8111-111111111111',
  full_name: 'Admin User',
  email: 'admin@aisalesflow.local',
  role: 'admin',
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
  normalized_name: 'acme cloud corp',
  website: 'https://acmecloud.io',
  domain: 'acmecloud.io',
  industry: 'SaaS',
  company_size: 'medium',
  country: 'USA',
  city: 'Austin',
  linkedin_url: 'https://www.linkedin.com/company/acme-cloud',
  description: 'Cloud infrastructure provider.',
  created_by_id: ADMIN_USER.id,
  is_archived: false,
  created_at: '2026-12-18T09:00:00Z',
  updated_at: '2026-12-20T10:30:00Z',
};

function renderCompaniesRoute({ initialEntries = ['/companies'], user = ADMIN_USER } = {}) {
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
}

describe('Companies Management Module', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    companiesApi.fetchCompanyUsers.mockResolvedValue({
      items: [ADMIN_USER],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    companiesApi.fetchCompanyContacts.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });
    companiesApi.fetchCompanyLeads.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });
  });

  it('renders loading, empty, error, and populated DataGrid states on /companies', async () => {
    let resolveCompanies;
    companiesApi.fetchCompanies.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveCompanies = resolve;
        })
    );

    renderCompaniesRoute();
    expect(screen.getByText(/loading companies\.\.\./i)).toBeInTheDocument();

    resolveCompanies({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    expect(
      await screen.findByText(/no companies in this workspace yet/i)
    ).toBeInTheDocument();

    companiesApi.fetchCompanies.mockRejectedValueOnce({
      response: { status: 500, data: { detail: 'Company service error.' } },
    });
    await userEvent.click(screen.getByRole('button', { name: /refresh/i }));
    expect(await screen.findByText(/company service error/i)).toBeInTheDocument();

    companiesApi.fetchCompanies.mockResolvedValueOnce({
      items: [SAMPLE_COMPANY],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    await userEvent.click(screen.getByRole('button', { name: /retry/i }));

    expect(
      await screen.findByRole('link', { name: SAMPLE_COMPANY.name })
    ).toBeInTheDocument();
    expect(screen.getByText('acmecloud.io')).toBeInTheDocument();
    expect(screen.getByText('Austin, USA')).toBeInTheDocument();
  }, 15000);

  it('supports search, company_size filtering, and server-side pagination', async () => {
    const user = userEvent.setup();
    companiesApi.fetchCompanies.mockResolvedValue({
      items: [SAMPLE_COMPANY],
      total: 30,
      page: 1,
      page_size: 20,
      total_pages: 2,
    });

    renderCompaniesRoute();
    await screen.findByRole('link', { name: SAMPLE_COMPANY.name });

    await user.click(screen.getByRole('button', { name: /go to next page/i }));
    await waitFor(() => {
      expect(companiesApi.fetchCompanies).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 2, page_size: 20, is_archived: false })
      );
    });

    await user.click(screen.getByLabelText(/company size/i));
    await user.click(screen.getByRole('option', { name: /^enterprise$/i }));
    await waitFor(() => {
      expect(companiesApi.fetchCompanies).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, company_size: 'enterprise' })
      );
    });

    fireEvent.change(
      screen.getByPlaceholderText(/search by name, domain, industry, or location/i),
      { target: { value: 'Acme' } }
    );
    await waitFor(
      () => {
        expect(companiesApi.fetchCompanies).toHaveBeenLastCalledWith(
          expect.objectContaining({ search: 'Acme', page: 1 })
        );
      },
      { timeout: 1500 }
    );
  }, 15000);

  it('validates and creates a company and surfaces duplicate domain 409 conflict', async () => {
    const user = userEvent.setup();
    companiesApi.fetchCompanies.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderCompaniesRoute();
    await screen.findByText(/no companies in this workspace yet/i);

    await user.click(screen.getAllByRole('button', { name: /create company/i })[0]);
    const dialog = await screen.findByRole('dialog', { name: /create new company/i });

    await user.click(within(dialog).getByRole('button', { name: /^create company$/i }));
    expect(
      await within(dialog).findByText('Company name is required.')
    ).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/company name/i), {
      target: { value: 'Nova Systems' },
    });
    fireEvent.change(within(dialog).getByLabelText(/^domain$/i), {
      target: { value: 'not valid domain' },
    });
    await user.click(within(dialog).getByRole('button', { name: /^create company$/i }));
    expect(
      await within(dialog).findByText(/domain must be a valid hostname/i)
    ).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/^domain$/i), {
      target: { value: 'NOVASYSTEMS.IO' },
    });

    companiesApi.createCompany.mockRejectedValueOnce({
      response: {
        status: 409,
        data: { detail: 'An active company with this domain already exists.' },
      },
    });
    await user.click(within(dialog).getByRole('button', { name: /^create company$/i }));
    expect(
      await within(dialog).findByText(/active company with this domain already exists/i)
    ).toBeInTheDocument();

    companiesApi.createCompany.mockResolvedValueOnce({
      ...SAMPLE_COMPANY,
      name: 'Nova Systems',
      domain: 'novasystems.io',
    });
    await user.click(within(dialog).getByRole('button', { name: /^create company$/i }));

    await waitFor(() => {
      expect(companiesApi.createCompany).toHaveBeenLastCalledWith(
        expect.objectContaining({
          name: 'Nova Systems',
          domain: 'novasystems.io',
        }),
        expect.anything()
      );
    });
  }, 15000);

  it('edits only changed company fields via PATCH /companies/{id}', async () => {
    const user = userEvent.setup();
    companiesApi.fetchCompanies.mockResolvedValue({
      items: [SAMPLE_COMPANY],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    companiesApi.updateCompany.mockResolvedValueOnce({
      ...SAMPLE_COMPANY,
      industry: 'Enterprise AI',
    });

    renderCompaniesRoute();
    await screen.findByRole('link', { name: SAMPLE_COMPANY.name });

    await user.click(screen.getByRole('button', { name: `Edit ${SAMPLE_COMPANY.name}` }));
    const dialog = await screen.findByRole('dialog', { name: /edit company details/i });

    fireEvent.change(within(dialog).getByLabelText(/industry/i), {
      target: { value: 'Enterprise AI' },
    });
    await user.click(within(dialog).getByRole('button', { name: /save changes/i }));

    await waitFor(() => {
      expect(companiesApi.updateCompany).toHaveBeenCalledWith(
        {
          companyId: SAMPLE_COMPANY.id,
          payload: { industry: 'Enterprise AI' },
        },
        expect.anything()
      );
    });
  }, 15000);

  it('renders CompanyDetailsPage with associated contacts and leads and supports archiving', async () => {
    const user = userEvent.setup();
    companiesApi.fetchCompanyById.mockResolvedValue(SAMPLE_COMPANY);
    companiesApi.fetchCompanyContacts.mockResolvedValue({
      items: [
        {
          id: 'bbbb1111-1111-4111-8111-111111111111',
          full_name: 'Priya Sharma',
          job_title: 'CTO',
          email: 'priya@acmecloud.io',
          phone: '+1-555-0100',
          is_primary: true,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    companiesApi.fetchCompanyLeads.mockResolvedValue({
      items: [
        {
          id: 'cccc1111-1111-4111-8111-111111111111',
          title: 'Cloud Migration Deal',
          status: 'qualified',
          priority: 'high',
          updated_at: '2026-12-20T10:30:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    renderCompaniesRoute({ initialEntries: [`/companies/${SAMPLE_COMPANY.id}`] });

    expect(
      await screen.findByRole('heading', { name: SAMPLE_COMPANY.name })
    ).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Priya Sharma' })).toBeInTheDocument();
    expect(screen.getByText('Primary')).toBeInTheDocument();
    expect(
      await screen.findByRole('link', { name: 'Cloud Migration Deal' })
    ).toBeInTheDocument();

    companiesApi.archiveCompany.mockResolvedValueOnce({
      ...SAMPLE_COMPANY,
      is_archived: true,
    });
    await user.click(screen.getByRole('button', { name: /^archive$/i }));
    const confirmDialog = await screen.findByRole('dialog', { name: /archive company/i });
    await user.click(
      within(confirmDialog).getByRole('button', { name: /^archive company$/i })
    );

    await waitFor(() => {
      expect(companiesApi.archiveCompany).toHaveBeenCalledWith(
        SAMPLE_COMPANY.id,
        expect.anything()
      );
    });
  }, 15000);

  it('handles 404 company details and enforces role permissions cleanly', async () => {
    companiesApi.fetchCompanyById.mockRejectedValueOnce({
      response: { status: 404, data: { detail: 'Company not found.' } },
    });

    renderCompaniesRoute({
      initialEntries: [`/companies/${SAMPLE_COMPANY.id}`],
      user: EXEC_USER,
    });

    expect((await screen.findAllByText(/company not found/i)).length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: /back to companies/i })).toBeInTheDocument();

    companiesApi.fetchCompanies.mockResolvedValue({
      items: [SAMPLE_COMPANY],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    renderCompaniesRoute({ initialEntries: ['/companies'], user: EXEC_USER });
    await screen.findByRole('link', { name: SAMPLE_COMPANY.name });
    expect(screen.getByText(/visibility: own records/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: `Archive ${SAMPLE_COMPANY.name}` })
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: `Edit ${SAMPLE_COMPANY.name}` })
    ).toBeInTheDocument();

    renderCompaniesRoute({
      initialEntries: ['/companies'],
      user: {
        id: '99999999-9999-4999-8999-999999999999',
        full_name: 'No Companies Viewer',
        email: 'nocomp@aisalesflow.local',
        role: 'custom',
        permissions: ['leads:read'],
      },
    });
    expect(await screen.findByText(/access restricted/i)).toBeInTheDocument();
  }, 15000);
});
