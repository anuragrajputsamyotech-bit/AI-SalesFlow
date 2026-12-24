import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import {
  archiveCompany,
  createCompany,
  fetchCompanies,
  fetchCompanyById,
  fetchCompanyContacts,
  fetchCompanyLeads,
  fetchCompanyUsers,
  updateCompany,
} from '../api/companiesApi';

export const companyKeys = {
  all: ['companies'],
  lists: () => [...companyKeys.all, 'list'],
  list: (filters) => [...companyKeys.lists(), filters],
  details: () => [...companyKeys.all, 'detail'],
  detail: (companyId) => [...companyKeys.details(), companyId],
  contacts: (companyId) => [...companyKeys.all, 'contacts', companyId],
  leads: (companyId) => [...companyKeys.all, 'leads', companyId],
  users: () => [...companyKeys.all, 'users'],
};

export function useCompaniesListQuery(filters, { enabled = true } = {}) {
  return useQuery({
    queryKey: companyKeys.list(filters),
    queryFn: () => fetchCompanies(filters),
    enabled,
    placeholderData: (previousData) => previousData,
  });
}

export function useCompanyDetailQuery(companyId, { enabled = true } = {}) {
  return useQuery({
    queryKey: companyKeys.detail(companyId),
    queryFn: () => fetchCompanyById(companyId),
    enabled: Boolean(companyId) && enabled,
  });
}

export function useCompanyContactsQuery(companyId, { enabled = true } = {}) {
  return useQuery({
    queryKey: companyKeys.contacts(companyId),
    queryFn: () => fetchCompanyContacts(companyId),
    enabled: Boolean(companyId) && enabled,
  });
}

export function useCompanyLeadsQuery(companyId, { enabled = true } = {}) {
  return useQuery({
    queryKey: companyKeys.leads(companyId),
    queryFn: () => fetchCompanyLeads(companyId),
    enabled: Boolean(companyId) && enabled,
  });
}

export function useCompanyUserMap() {
  const { user, can } = useAuth();
  const canReadUsers = can(PERMISSIONS.USERS_READ);

  const usersQuery = useQuery({
    queryKey: companyKeys.users(),
    queryFn: () => fetchCompanyUsers({ page: 1, page_size: 100 }),
    enabled: canReadUsers,
    staleTime: 60_000,
  });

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

  return { userMap, canReadUsers };
}

export function useCreateCompanyMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createCompany,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: companyKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'companies'] });
      queryClient.invalidateQueries({ queryKey: ['contact-references', 'companies'] });
      if (created?.id) {
        queryClient.setQueryData(companyKeys.detail(created.id), created);
      }
    },
  });
}

export function useUpdateCompanyMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateCompany,
    onSuccess: (updated, variables) => {
      const companyId = updated?.id || variables?.companyId;
      queryClient.invalidateQueries({ queryKey: companyKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'companies'] });
      queryClient.invalidateQueries({ queryKey: ['contact-references', 'companies'] });
      if (companyId) {
        queryClient.setQueryData(companyKeys.detail(companyId), updated);
      }
    },
  });
}

export function useArchiveCompanyMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: archiveCompany,
    onSuccess: (updated, companyId) => {
      const resolvedId = updated?.id || companyId;
      queryClient.invalidateQueries({ queryKey: companyKeys.lists() });
      queryClient.invalidateQueries({ queryKey: ['lead-references', 'companies'] });
      queryClient.invalidateQueries({ queryKey: ['contact-references', 'companies'] });
      if (resolvedId) {
        queryClient.setQueryData(companyKeys.detail(resolvedId), updated);
      }
    },
  });
}
