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

export async function fetchCompanies(params = {}) {
  const response = await httpClient.get('/companies', {
    params: cleanQueryParams(params),
  });
  return response.data;
}

export async function fetchCompanyById(companyId) {
  const response = await httpClient.get(`/companies/${companyId}`);
  return response.data;
}

export async function createCompany(payload) {
  const response = await httpClient.post('/companies', payload);
  return response.data;
}

export async function updateCompany({ companyId, payload }) {
  const response = await httpClient.patch(`/companies/${companyId}`, payload);
  return response.data;
}

export async function archiveCompany(companyId) {
  const response = await httpClient.patch(`/companies/${companyId}/archive`);
  return response.data;
}

export async function fetchCompanyContacts(companyId, params = {}) {
  const response = await httpClient.get('/contacts', {
    params: cleanQueryParams({
      company_id: companyId,
      is_archived: false,
      page: 1,
      page_size: 20,
      ...params,
    }),
  });
  return response.data;
}

export async function fetchCompanyLeads(companyId, params = {}) {
  const response = await httpClient.get('/leads', {
    params: cleanQueryParams({
      company_id: companyId,
      is_archived: false,
      page: 1,
      page_size: 20,
      ...params,
    }),
  });
  return response.data;
}

export async function fetchCompanyUsers(params = { page: 1, page_size: 100 }) {
  const response = await httpClient.get('/users', {
    params: cleanQueryParams(params),
  });
  return response.data;
}
