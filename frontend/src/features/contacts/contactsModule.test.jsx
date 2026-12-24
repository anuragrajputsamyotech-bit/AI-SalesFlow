import { MemoryRouter } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '../../app/App';
import AppRouter from '../../app/router';
import { createAppStore } from '../../app/store';
import * as contactsApi from './api/contactsApi';

vi.mock('./api/contactsApi', () => ({
  fetchContacts: vi.fn(),
  fetchContactById: vi.fn(),
  createContact: vi.fn(),
  updateContact: vi.fn(),
  archiveContact: vi.fn(),
  fetchContactCompanyOptions: vi.fn(),
  fetchContactCompanyById: vi.fn(),
  fetchContactLeads: vi.fn(),
  fetchContactUsers: vi.fn(),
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

const COMPANY_A = {
  id: 'aaaa1111-1111-4111-8111-111111111111',
  name: 'Acme Cloud Corp',
  domain: 'acmecloud.io',
  is_archived: false,
};

const COMPANY_B = {
  id: 'aaaa2222-2222-4222-8222-222222222222',
  name: 'Beta Labs Inc',
  domain: 'betalabs.io',
  is_archived: false,
};

const SAMPLE_CONTACT = {
  id: 'bbbb1111-1111-4111-8111-111111111111',
  company_id: COMPANY_A.id,
  full_name: 'Priya Sharma',
  email: 'priya@acmecloud.io',
  phone: '+1-555-0100',
  job_title: 'VP Engineering',
  linkedin_url: 'https://www.linkedin.com/in/priya-sharma',
  is_primary: true,
  notes: 'Decision maker for engineering tools.',
  created_by_id: ADMIN_USER.id,
  is_archived: false,
  created_at: '2026-12-18T09:00:00Z',
  updated_at: '2026-12-20T10:30:00Z',
};

function renderContactsRoute({ initialEntries = ['/contacts'], user = ADMIN_USER } = {}) {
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

describe('Contacts Management Module', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    contactsApi.fetchContactCompanyOptions.mockResolvedValue({
      items: [COMPANY_A, COMPANY_B],
      total: 2,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    contactsApi.fetchContactUsers.mockResolvedValue({
      items: [ADMIN_USER],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    contactsApi.fetchContactLeads.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });
  });

  it('renders loading, empty, error, and populated DataGrid states on /contacts', async () => {
    let resolveContacts;
    contactsApi.fetchContacts.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveContacts = resolve;
        })
    );

    renderContactsRoute();
    expect(screen.getByText(/loading contacts\.\.\./i)).toBeInTheDocument();

    resolveContacts({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    expect(
      await screen.findByText(/no contacts in this workspace yet/i)
    ).toBeInTheDocument();

    contactsApi.fetchContacts.mockRejectedValueOnce({
      response: { status: 500, data: { detail: 'Contact query failed.' } },
    });
    await userEvent.click(screen.getByRole('button', { name: /refresh/i }));
    expect(await screen.findByText(/contact query failed/i)).toBeInTheDocument();

    contactsApi.fetchContacts.mockResolvedValueOnce({
      items: [SAMPLE_CONTACT],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    await userEvent.click(screen.getByRole('button', { name: /retry/i }));

    expect(
      await screen.findByRole('link', { name: SAMPLE_CONTACT.full_name })
    ).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: COMPANY_A.name })
    ).toBeInTheDocument();
    expect(screen.getByText('priya@acmecloud.io')).toBeInTheDocument();
    expect(screen.getAllByText('Primary').length).toBeGreaterThanOrEqual(2);
  }, 15000);

  it('supports search, company/primary filters, and server-side pagination', async () => {
    const user = userEvent.setup();
    contactsApi.fetchContacts.mockResolvedValue({
      items: [SAMPLE_CONTACT],
      total: 30,
      page: 1,
      page_size: 20,
      total_pages: 2,
    });

    renderContactsRoute();
    await screen.findByRole('link', { name: SAMPLE_CONTACT.full_name });

    await user.click(screen.getByRole('button', { name: /go to next page/i }));
    await waitFor(() => {
      expect(contactsApi.fetchContacts).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 2, page_size: 20, is_archived: false })
      );
    });

    await user.click(screen.getByLabelText(/primary role/i));
    await user.click(screen.getByRole('option', { name: /primary only/i }));
    await waitFor(() => {
      expect(contactsApi.fetchContacts).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, is_primary: true })
      );
    });

    fireEvent.change(
      screen.getByPlaceholderText(/search by name, email, phone, or job title/i),
      { target: { value: 'Priya' } }
    );
    await waitFor(
      () => {
        expect(contactsApi.fetchContacts).toHaveBeenLastCalledWith(
          expect.objectContaining({ search: 'Priya', page: 1 })
        );
      },
      { timeout: 1500 }
    );
  }, 15000);

  it('validates primary-company rule, email/phone format, and surfaces 409 conflicts on create', async () => {
    const user = userEvent.setup();
    contactsApi.fetchContacts.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 0,
    });

    renderContactsRoute();
    await screen.findByText(/no contacts in this workspace yet/i);

    await user.click(screen.getAllByRole('button', { name: /create contact/i })[0]);
    const dialog = await screen.findByRole('dialog', { name: /create new contact/i });

    // Primary switch disabled when standalone (no company selected)
    const primarySwitch = within(dialog).getByLabelText(/primary company contact/i);
    expect(primarySwitch).toBeDisabled();

    await user.click(within(dialog).getByRole('button', { name: /^create contact$/i }));
    expect(await within(dialog).findByText('Full name is required.')).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/full name/i), {
      target: { value: 'Rohan Mehta' },
    });
    fireEvent.change(within(dialog).getByLabelText(/work email/i), {
      target: { value: 'invalid-email' },
    });
    await user.click(within(dialog).getByRole('button', { name: /^create contact$/i }));
    expect(
      await within(dialog).findByText('Invalid email address format.')
    ).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/work email/i), {
      target: { value: 'ROHAN@ACMECLOUD.IO' },
    });

    await user.click(within(dialog).getByLabelText(/company \(optional\)/i));
    await user.click(screen.getByRole('option', { name: /acme cloud corp/i }));
    expect(primarySwitch).not.toBeDisabled();
    await user.click(primarySwitch);

    contactsApi.createContact.mockRejectedValueOnce({
      response: {
        status: 409,
        data: { detail: 'An active primary contact already exists for this company.' },
      },
    });
    await user.click(within(dialog).getByRole('button', { name: /^create contact$/i }));
    expect(
      await within(dialog).findByText(/active primary contact already exists/i)
    ).toBeInTheDocument();

    // Uncheck primary and succeed
    await user.click(primarySwitch);
    contactsApi.createContact.mockResolvedValueOnce({
      ...SAMPLE_CONTACT,
      full_name: 'Rohan Mehta',
      email: 'rohan@acmecloud.io',
      is_primary: false,
    });
    await user.click(within(dialog).getByRole('button', { name: /^create contact$/i }));

    await waitFor(() => {
      expect(contactsApi.createContact).toHaveBeenLastCalledWith(
        expect.objectContaining({
          full_name: 'Rohan Mehta',
          email: 'rohan@acmecloud.io',
          company_id: COMPANY_A.id,
          is_primary: false,
        }),
        expect.anything()
      );
    });
  }, 25000);

  it('edits company association and handles 409 lead conflict on reassignment', async () => {
    const user = userEvent.setup();
    contactsApi.fetchContacts.mockResolvedValue({
      items: [SAMPLE_CONTACT],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });

    renderContactsRoute();
    await screen.findByRole('link', { name: SAMPLE_CONTACT.full_name });

    await user.click(
      screen.getByRole('button', { name: `Edit ${SAMPLE_CONTACT.full_name}` })
    );
    const dialog = await screen.findByRole('dialog', { name: /edit contact details/i });

    await user.click(within(dialog).getByLabelText(/company \(optional\)/i));
    await user.click(screen.getByRole('option', { name: /beta labs inc/i }));

    contactsApi.updateContact.mockRejectedValueOnce({
      response: {
        status: 409,
        data: {
          detail:
            'Contact cannot be reassigned to a company that conflicts with existing leads.',
        },
      },
    });
    await user.click(within(dialog).getByRole('button', { name: /save changes/i }));

    expect(
      await within(dialog).findByText(/conflicts with existing leads/i)
    ).toBeInTheDocument();

    contactsApi.updateContact.mockResolvedValueOnce({
      ...SAMPLE_CONTACT,
      company_id: COMPANY_B.id,
    });
    await user.click(within(dialog).getByRole('button', { name: /save changes/i }));

    await waitFor(() => {
      expect(contactsApi.updateContact).toHaveBeenLastCalledWith(
        {
          contactId: SAMPLE_CONTACT.id,
          payload: { company_id: COMPANY_B.id },
        },
        expect.anything()
      );
    });
  }, 25000);

  it('renders ContactDetailsPage with linked company & leads and supports archiving', async () => {
    const user = userEvent.setup();
    contactsApi.fetchContactById.mockResolvedValue(SAMPLE_CONTACT);
    contactsApi.fetchContactLeads.mockResolvedValue({
      items: [
        {
          id: 'cccc1111-1111-4111-8111-111111111111',
          title: 'Enterprise Support Portal',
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

    renderContactsRoute({ initialEntries: [`/contacts/${SAMPLE_CONTACT.id}`] });

    expect(
      await screen.findByRole('heading', { level: 1, name: SAMPLE_CONTACT.full_name })
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: COMPANY_A.name })).toBeInTheDocument();
    expect(
      await screen.findByRole('link', { name: 'Enterprise Support Portal' })
    ).toBeInTheDocument();

    contactsApi.archiveContact.mockResolvedValueOnce({
      ...SAMPLE_CONTACT,
      is_archived: true,
    });
    await user.click(screen.getByRole('button', { name: /^archive$/i }));
    const confirmDialog = await screen.findByRole('dialog', { name: /archive contact/i });
    await user.click(
      within(confirmDialog).getByRole('button', { name: /^archive contact$/i })
    );

    await waitFor(() => {
      expect(contactsApi.archiveContact).toHaveBeenCalledWith(
        SAMPLE_CONTACT.id,
        expect.anything()
      );
    });
  }, 15000);

  it('handles 404 contact details and enforces role permissions cleanly', async () => {
    contactsApi.fetchContactById.mockRejectedValueOnce({
      response: { status: 404, data: { detail: 'Contact not found.' } },
    });

    renderContactsRoute({
      initialEntries: [`/contacts/${SAMPLE_CONTACT.id}`],
      user: EXEC_USER,
    });

    expect((await screen.findAllByText(/contact not found/i)).length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: /back to contacts/i })).toBeInTheDocument();

    contactsApi.fetchContacts.mockResolvedValue({
      items: [SAMPLE_CONTACT],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    renderContactsRoute({ initialEntries: ['/contacts'], user: EXEC_USER });
    await screen.findByRole('link', { name: SAMPLE_CONTACT.full_name });
    expect(screen.getByText(/visibility: own records/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: `Archive ${SAMPLE_CONTACT.full_name}` })
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: `Edit ${SAMPLE_CONTACT.full_name}` })
    ).toBeInTheDocument();

    renderContactsRoute({
      initialEntries: ['/contacts'],
      user: {
        id: '99999999-9999-4999-8999-999999999999',
        full_name: 'No Contacts Viewer',
        email: 'nocontacts@aisalesflow.local',
        role: 'custom',
        permissions: ['leads:read'],
      },
    });
    expect(await screen.findByText(/access restricted/i)).toBeInTheDocument();
  }, 15000);
});
