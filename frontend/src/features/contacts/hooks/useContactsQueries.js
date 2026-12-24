import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import {
  archiveContact,
  createContact,
  fetchContactById,
  fetchContactCompanyById,
  fetchContactCompanyOptions,
  fetchContactLeads,
  fetchContacts,
  fetchContactUsers,
  updateContact,
} from '../api/contactsApi';

export const contactKeys = {
  all: ['contacts'],
  lists: () => [...contactKeys.all, 'list'],
  list: (filters) => [...contactKeys.lists(), filters],
  details: () => [...contactKeys.all, 'detail'],
  detail: (contactId) => [...contactKeys.details(), contactId],
  leads: (contactId) => [...contactKeys.all, 'leads', contactId],
  references: () => ['contact-references'],
  companies: () => [...contactKeys.references(), 'companies'],
  company: (companyId) => [...contactKeys.references(), 'company', companyId],
  users: () => [...contactKeys.references(), 'users'],
};

export function useContactsListQuery(filters, { enabled = true } = {}) {
  return useQuery({
    queryKey: contactKeys.list(filters),
    queryFn: () => fetchContacts(filters),
    enabled,
    placeholderData: (previousData) => previousData,
  });
}

export function useContactDetailQuery(contactId, { enabled = true } = {}) {
  return useQuery({
    queryKey: contactKeys.detail(contactId),
    queryFn: () => fetchContactById(contactId),
    enabled: Boolean(contactId) && enabled,
  });
}

export function useContactLeadsQuery(contactId, { enabled = true } = {}) {
  return useQuery({
    queryKey: contactKeys.leads(contactId),
    queryFn: () => fetchContactLeads(contactId),
    enabled: Boolean(contactId) && enabled,
  });
}

export function useContactReferenceOptions() {
  const { user, can } = useAuth();
  const canReadCompanies = can(PERMISSIONS.COMPANIES_READ);
  const canReadUsers = can(PERMISSIONS.USERS_READ);

  const companiesQuery = useQuery({
    queryKey: contactKeys.companies(),
    queryFn: () =>
      fetchContactCompanyOptions({ page: 1, page_size: 100, is_archived: false }),
    enabled: canReadCompanies,
    staleTime: 60_000,
  });

  const usersQuery = useQuery({
    queryKey: contactKeys.users(),
    queryFn: () => fetchContactUsers({ page: 1, page_size: 100 }),
    enabled: canReadUsers,
    staleTime: 60_000,
  });

  const companies = useMemo(
    () => companiesQuery.data?.items || [],
    [companiesQuery.data]
  );

  const companyMap = useMemo(() => {
    const map = new Map();
    for (const company of companies) {
      map.set(company.id, company);
    }
    return map;
  }, [companies]);

  const userMap = useMemo(() => {
    const map = new Map();
    for (const account of usersQuery.data?.items || []) {
      map.set(account.id, account);
    }
    if (user?.id && !map.has(user.id)) {
      map.set(user.id, user);
    }
    return map;
  }, [usersQuery.data, user]);

  return {
    companies,
    companyMap,
    userMap,
    canReadCompanies,
    canReadUsers,
    isLoadingReferences: companiesQuery.isLoading || usersQuery.isLoading,
  };
}

export function useContactCompanyDetailQuery(companyId, { enabled = true } = {}) {
  return useQuery({
    queryKey: contactKeys.company(companyId),
    queryFn: () => fetchContactCompanyById(companyId),
    enabled: Boolean(companyId) && enabled,
    staleTime: 60_000,
  });
}

export function useCreateContactMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createContact,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: contactKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'contacts'] });
      if (created?.company_id) {
        queryClient.invalidateQueries({
          queryKey: ['companies', 'contacts', created.company_id],
        });
      }
      if (created?.id) {
        queryClient.setQueryData(contactKeys.detail(created.id), created);
      }
    },
  });
}

export function useUpdateContactMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateContact,
    onSuccess: (updated, variables) => {
      const contactId = updated?.id || variables?.contactId;
      queryClient.invalidateQueries({ queryKey: contactKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'contacts'] });
      queryClient.invalidateQueries({ queryKey: ['companies', 'contacts'] });
      if (contactId) {
        queryClient.setQueryData(contactKeys.detail(contactId), updated);
      }
    },
  });
}

export function useArchiveContactMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: archiveContact,
    onSuccess: (updated, contactId) => {
      const resolvedId = updated?.id || contactId;
      queryClient.invalidateQueries({ queryKey: contactKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'contacts'] });
      queryClient.invalidateQueries({ queryKey: ['companies', 'contacts'] });
      if (resolvedId) {
        queryClient.setQueryData(contactKeys.detail(resolvedId), updated);
      }
    },
  });
}
