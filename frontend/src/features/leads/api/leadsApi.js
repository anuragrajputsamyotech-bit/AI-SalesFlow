import { httpClient } from '../../../services/api/httpClient';

function cleanQueryParams(params = {}) {
  const cleaned = {};
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      cleaned[key] = value;
    }
  }
  return cleaned;
}

export async function fetchLeads(params = {}) {
  const response = await httpClient.get('/leads', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchLeadById(leadId) {
  const response = await httpClient.get(`/leads/${leadId}`);
  return response.data;
}

export async function createLead(payload) {
  const response = await httpClient.post('/leads', payload);
  return response.data;
}

export async function updateLead({ leadId, payload }) {
  const response = await httpClient.patch(`/leads/${leadId}`, payload);
  return response.data;
}

export async function archiveLead(leadId) {
  const response = await httpClient.patch(`/leads/${leadId}/archive`);
  return response.data;
}

export async function assignLead({ leadId, assigned_to_id }) {
  const response = await httpClient.patch(`/leads/${leadId}/assign`, {
    assigned_to_id: assigned_to_id || null,
  });
  return response.data;
}

export async function transitionLeadStatus({ leadId, status, close_reason = null }) {
  const response = await httpClient.patch(`/leads/${leadId}/status`, {
    status,
    close_reason: close_reason || null,
  });
  return response.data;
}

export async function fetchLeadActivities(leadId, params = {}) {
  const response = await httpClient.get(`/leads/${leadId}/activities`, {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function createLeadActivity({ leadId, payload }) {
  const response = await httpClient.post(`/leads/${leadId}/activities`, payload);
  return response.data;
}

export async function fetchCompanyOptions(params = { page: 1, page_size: 100, is_archived: false }) {
  const response = await httpClient.get('/companies', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchCompanyById(companyId) {
  const response = await httpClient.get(`/companies/${companyId}`);
  return response.data;
}

export async function fetchContactOptions(params = { page: 1, page_size: 100, is_archived: false }) {
  const response = await httpClient.get('/contacts', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchContactById(contactId) {
  const response = await httpClient.get(`/contacts/${contactId}`);
  return response.data;
}

export async function fetchUserOptions(params = { page: 1, page_size: 100, is_active: true }) {
  const response = await httpClient.get('/users', {
    params: cleanQueryParams(params),
  });
  return response.data;
}
