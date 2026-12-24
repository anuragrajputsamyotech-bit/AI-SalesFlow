import { Navigate, Route, Routes } from 'react-router-dom';

import ModulePlaceholderPage from '../components/common/ModulePlaceholderPage';
import AppShell from '../components/layout/AppShell';
import ProtectedRoute from '../features/auth/components/ProtectedRoute';
import PublicOnlyRoute from '../features/auth/components/PublicOnlyRoute';
import LoginPage from '../features/auth/pages/LoginPage';
import CompaniesPage from '../features/companies/pages/CompaniesPage';
import CompanyDetailsPage from '../features/companies/pages/CompanyDetailsPage';
import ContactDetailsPage from '../features/contacts/pages/ContactDetailsPage';
import ContactsPage from '../features/contacts/pages/ContactsPage';
import DashboardPage from '../features/dashboard/pages/DashboardPage';
import LeadDetailsPage from '../features/leads/pages/LeadDetailsPage';
import LeadsPage from '../features/leads/pages/LeadsPage';

export default function AppRouter() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<LoginPage />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/leads/:leadId" element={<LeadDetailsPage />} />
          <Route path="/companies" element={<CompaniesPage />} />
          <Route path="/companies/:companyId" element={<CompanyDetailsPage />} />
          <Route path="/contacts" element={<ContactsPage />} />
          <Route path="/contacts/:contactId" element={<ContactDetailsPage />} />
          <Route path="/research" element={<ModulePlaceholderPage path="/research" />} />
          <Route path="/developers" element={<ModulePlaceholderPage path="/developers" />} />
          <Route path="/activities" element={<ModulePlaceholderPage path="/activities" />} />
          <Route path="/users" element={<ModulePlaceholderPage path="/users" />} />
        </Route>
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
