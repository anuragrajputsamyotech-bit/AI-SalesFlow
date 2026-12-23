import BusinessOutlinedIcon from '@mui/icons-material/BusinessOutlined';
import ContactsOutlinedIcon from '@mui/icons-material/ContactsOutlined';
import DashboardOutlinedIcon from '@mui/icons-material/DashboardOutlined';
import EngineeringOutlinedIcon from '@mui/icons-material/EngineeringOutlined';
import ManageAccountsOutlinedIcon from '@mui/icons-material/ManageAccountsOutlined';
import TimelineOutlinedIcon from '@mui/icons-material/TimelineOutlined';
import TrackChangesOutlinedIcon from '@mui/icons-material/TrackChangesOutlined';
import TravelExploreOutlinedIcon from '@mui/icons-material/TravelExploreOutlined';

import { PERMISSIONS } from '../../utils/permissions';

export const NAV_ITEMS = [
  {
    key: 'dashboard',
    label: 'Dashboard',
    path: '/dashboard',
    icon: DashboardOutlinedIcon,
    permission: null,
    status: 'active',
  },
  {
    key: 'leads',
    label: 'Leads',
    path: '/leads',
    icon: TrackChangesOutlinedIcon,
    permission: PERMISSIONS.LEADS_READ,
    status: 'placeholder',
    phaseLabel: 'Next',
    description:
      'Pipeline management, lead qualification, ownership assignment, and status progression.',
  },
  {
    key: 'companies',
    label: 'Companies',
    path: '/companies',
    icon: BusinessOutlinedIcon,
    permission: PERMISSIONS.COMPANIES_READ,
    status: 'placeholder',
    phaseLabel: 'Next',
    description:
      'Client company profiles, domain deduplication, and account hierarchies.',
  },
  {
    key: 'contacts',
    label: 'Contacts',
    path: '/contacts',
    icon: ContactsOutlinedIcon,
    permission: PERMISSIONS.CONTACTS_READ,
    status: 'placeholder',
    phaseLabel: 'Next',
    description:
      'Decision-makers, primary account contacts, and verified communication details.',
  },
  {
    key: 'research',
    label: 'Research',
    path: '/research',
    icon: TravelExploreOutlinedIcon,
    permission: PERMISSIONS.LEADS_READ,
    status: 'placeholder',
    phaseLabel: 'Planned',
    description:
      'AI-assisted prospect research, company intelligence, and technical need discovery.',
  },
  {
    key: 'developers',
    label: 'Developer Inventory',
    path: '/developers',
    icon: EngineeringOutlinedIcon,
    permission: null,
    status: 'placeholder',
    phaseLabel: 'Planned',
    description:
      'Available engineering bench capacity, tech stacks, and requirement matching.',
  },
  {
    key: 'activities',
    label: 'Activities',
    path: '/activities',
    icon: TimelineOutlinedIcon,
    permission: PERMISSIONS.LEAD_ACTIVITIES_READ,
    status: 'placeholder',
    phaseLabel: 'Next',
    description:
      'Chronological calls, emails, WhatsApp logs, meetings, and follow-up reminders.',
  },
  {
    key: 'users',
    label: 'User Management',
    path: '/users',
    icon: ManageAccountsOutlinedIcon,
    permission: PERMISSIONS.USERS_READ,
    status: 'placeholder',
    phaseLabel: 'Next',
    description:
      'Internal employee accounts, active session status, and role assignments.',
  },
];

export function findNavItemByPath(pathname) {
  return (
    NAV_ITEMS.find(
      (item) => pathname === item.path || pathname.startsWith(`${item.path}/`)
    ) || NAV_ITEMS[0]
  );
}
