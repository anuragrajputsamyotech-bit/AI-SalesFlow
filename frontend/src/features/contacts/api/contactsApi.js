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

export async function fetchContacts(params = {}) {
  const response = await httpClient.get('/contacts', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchContactById(contactId) {
  const response = await httpClient.get(`/contacts/${contactId}`);
  return response.data;
}

export async function createContact(payload) {
  const response = await httpClient.post('/contacts', payload);
  return response.data;
}

export async function updateContact({ contactId, payload }) {
  const response = await httpClient.patch(`/contacts/${contactId}`, payload);
  return response.data;
}

export async function archiveContact(contactId) {
  const response = await httpClient.patch(`/contacts/${contactId}/archive`);
  return response.data;
}

export async function fetchContactCompanyOptions(
  params = { page: 1, page_size: 100, is_archived: false }
) {
  const response = await httpClient.get('/companies', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchContactCompanyById(companyId) {
  const response = await httpClient.get(`/companies/${companyId}`);
  return response.data;
}

export async function fetchContactLeads(contactId, params = {}) {
  const response = await httpClient.get('/leads', {
    params: cleanQueryParams({
      primary_contact_id: contactId,
      is_archived: false,
      page: 1,
      page_size: 20,
      ...params,
    }),
  });
  return response.data;
}

export async function fetchContactUsers(params = { page: 1, page_size: 100 }) {
  const response = await httpClient.get('/users', {
    params: cleanQueryParams(params),
  });
  return response.data;
}
