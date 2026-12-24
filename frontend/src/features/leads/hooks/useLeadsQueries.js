import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { getUserPermissionSet, PERMISSIONS } from '../../../utils/permissions';
import { useAuth } from '../../auth/hooks/useAuth';
import {
  archiveLead,
  assignLead,
  createLead,
  createLeadActivity,
  fetchCompanyById,
  fetchCompanyOptions,
  fetchContactById,
  fetchContactOptions,
  fetchLeadActivities,
  fetchLeadById,
  fetchLeads,
  fetchUserOptions,
  transitionLeadStatus,
  updateLead,
} from '../api/leadsApi';

export const leadKeys = {
  all: ['leads'],
  lists: () => [...leadKeys.all, 'list'],
  list: (filters) => [...leadKeys.lists(), filters],
  details: () => [...leadKeys.all, 'detail'],
  detail: (leadId) => [...leadKeys.details(), leadId],
  activitiesRoot: (leadId) => [...leadKeys.all, 'activities', leadId],
  activities: (leadId, filters) => [...leadKeys.activitiesRoot(leadId), filters],
  references: () => ['lead-references'],
  companies: () => [...leadKeys.references(), 'companies'],
  company: (companyId) => [...leadKeys.references(), 'company', companyId],
  contacts: () => [...leadKeys.references(), 'contacts'],
  contact: (contactId) => [...leadKeys.references(), 'contact', contactId],
  users: () => [...leadKeys.references(), 'users'],
};

export function useLeadsListQuery(filters, { enabled = true } = {}) {
  return useQuery({
    queryKey: leadKeys.list(filters),
    queryFn: () => fetchLeads(filters),
    enabled,
    placeholderData: (previousData) => previousData,
  });
}

export function useLeadDetailQuery(leadId, { enabled = true } = {}) {
  return useQuery({
    queryKey: leadKeys.detail(leadId),
    queryFn: () => fetchLeadById(leadId),
    enabled: Boolean(leadId) && enabled,
  });
}

export function useLeadActivitiesQuery(leadId, filters = {}, { enabled = true } = {}) {
  return useQuery({
    queryKey: leadKeys.activities(leadId, filters),
    queryFn: () => fetchLeadActivities(leadId, filters),
    enabled: Boolean(leadId) && enabled,
  });
}

export function useLeadReferenceOptions() {
  const { user, can } = useAuth();
  const canReadCompanies = can(PERMISSIONS.COMPANIES_READ);
  const canReadContacts = can(PERMISSIONS.CONTACTS_READ);
  const canReadUsers = can(PERMISSIONS.USERS_READ);

  const companiesQuery = useQuery({
    queryKey: leadKeys.companies(),
    queryFn: () => fetchCompanyOptions({ page: 1, page_size: 100, is_archived: false }),
    enabled: canReadCompanies,
    staleTime: 60_000,
  });

  const contactsQuery = useQuery({
    queryKey: leadKeys.contacts(),
    queryFn: () => fetchContactOptions({ page: 1, page_size: 100, is_archived: false }),
    enabled: canReadContacts,
    staleTime: 60_000,
  });

  const usersQuery = useQuery({
    queryKey: leadKeys.users(),
    queryFn: () => fetchUserOptions({ page: 1, page_size: 100, is_active: true }),
    enabled: canReadUsers,
    staleTime: 60_000,
  });

  const companies = useMemo(
    () => companiesQuery.data?.items || [],
    [companiesQuery.data]
  );
  const contacts = useMemo(
    () => contactsQuery.data?.items || [],
    [contactsQuery.data]
  );
  const users = useMemo(
    () => usersQuery.data?.items || [],
    [usersQuery.data]
  );

  // Backend requires assignee to be active and have both leads:read and leads:update.
  const eligibleAssignees = useMemo(() => {
    return users.filter((candidate) => {
      if (candidate.is_active === false) {
        return false;
      }
      const permSet = getUserPermissionSet(candidate);
      return permSet.has(PERMISSIONS.LEADS_READ) && permSet.has(PERMISSIONS.LEADS_UPDATE);
    });
  }, [users]);

  const companyMap = useMemo(() => {
    const map = new Map();
    for (const company of companies) {
      map.set(company.id, company);
    }
    return map;
  }, [companies]);

  const contactMap = useMemo(() => {
    const map = new Map();
    for (const contact of contacts) {
      map.set(contact.id, contact);
    }
    return map;
  }, [contacts]);

  const userMap = useMemo(() => {
    const map = new Map();
    for (const account of users) {
      map.set(account.id, account);
    }
    if (user?.id && !map.has(user.id)) {
      map.set(user.id, user);
    }
    return map;
  }, [users, user]);

  return {
    companies,
    contacts,
    users,
    eligibleAssignees,
    companyMap,
    contactMap,
    userMap,
    canReadCompanies,
    canReadContacts,
    canReadUsers,
    isLoadingReferences:
      companiesQuery.isLoading || contactsQuery.isLoading || usersQuery.isLoading,
  };
}

export function useCompanyDetailQuery(companyId, { enabled = true } = {}) {
  return useQuery({
    queryKey: leadKeys.company(companyId),
    queryFn: () => fetchCompanyById(companyId),
    enabled: Boolean(companyId) && enabled,
    staleTime: 60_000,
  });
}

export function useContactDetailQuery(contactId, { enabled = true } = {}) {
  return useQuery({
    queryKey: leadKeys.contact(contactId),
    queryFn: () => fetchContactById(contactId),
    enabled: Boolean(contactId) && enabled,
    staleTime: 60_000,
  });
}

export function useCreateLeadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createLead,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      if (created?.id) {
        queryClient.setQueryData(leadKeys.detail(created.id), created);
      }
    },
  });
}

export function useUpdateLeadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateLead,
    onSuccess: (updated, variables) => {
      const leadId = updated?.id || variables?.leadId;
      queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      if (leadId) {
        queryClient.setQueryData(leadKeys.detail(leadId), updated);
        queryClient.invalidateQueries({ queryKey: leadKeys.activitiesRoot(leadId) });
      }
    },
  });
}

export function useArchiveLeadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: archiveLead,
    onSuccess: (updated, leadId) => {
      const resolvedId = updated?.id || leadId;
      queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      if (resolvedId) {
        queryClient.setQueryData(leadKeys.detail(resolvedId), updated);
        queryClient.invalidateQueries({ queryKey: leadKeys.activitiesRoot(resolvedId) });
      }
    },
  });
}

export function useAssignLeadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: assignLead,
    onSuccess: (updated, variables) => {
      const leadId = updated?.id || variables?.leadId;
      queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      if (leadId) {
        queryClient.setQueryData(leadKeys.detail(leadId), updated);
        queryClient.invalidateQueries({ queryKey: leadKeys.activitiesRoot(leadId) });
      }
    },
  });
}

export function useTransitionLeadStatusMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: transitionLeadStatus,
    onSuccess: (updated, variables) => {
      const leadId = updated?.id || variables?.leadId;
      queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      if (leadId) {
        queryClient.setQueryData(leadKeys.detail(leadId), updated);
        queryClient.invalidateQueries({ queryKey: leadKeys.activitiesRoot(leadId) });
      }
    },
  });
}

export function useCreateLeadActivityMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createLeadActivity,
    onSuccess: (_, variables) => {
      const leadId = variables?.leadId;
      if (leadId) {
        queryClient.invalidateQueries({ queryKey: leadKeys.activitiesRoot(leadId) });
        queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
        queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      }
    },
  });
}
