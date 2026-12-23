import { useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  AppBar,
  Avatar,
  Box,
  ButtonBase,
  Chip,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Stack,
  Toolbar,
  Typography,
} from '@mui/material';
import KeyboardArrowDownRoundedIcon from '@mui/icons-material/KeyboardArrowDownRounded';
import LogoutOutlinedIcon from '@mui/icons-material/LogoutOutlined';
import MenuIcon from '@mui/icons-material/Menu';
import PersonOutlineOutlinedIcon from '@mui/icons-material/PersonOutlineOutlined';

import { useAuth } from '../../features/auth/hooks/useAuth';
import { brandColors } from '../../theme/palette';
import { APP_CONFIG } from '../../utils/env';
import { formatRoleLabel } from '../../utils/permissions';
import { findNavItemByPath, NAV_ITEMS } from './navigationConfig';

const DRAWER_WIDTH = 264;

function getInitials(fullName) {
  if (!fullName) {
    return 'U';
  }
  const parts = fullName.trim().split(/\s+/);
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join('');
}

export default function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileAnchorEl, setProfileAnchorEl] = useState(null);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const { user, logout, can } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const currentNav = findNavItemByPath(location.pathname);
  const visibleNavItems = NAV_ITEMS.filter((item) => can(item.permission));
  const profileMenuOpen = Boolean(profileAnchorEl);

  const handleNavigate = (path) => {
    navigate(path);
    setMobileOpen(false);
  };

  const handleProfileMenuOpen = (event) => {
    setProfileAnchorEl(event.currentTarget);
  };

  const handleProfileMenuClose = () => {
    setProfileAnchorEl(null);
  };

  const handleLogout = async () => {
    setProfileAnchorEl(null);
    setIsLoggingOut(true);
    try {
      await logout();
      navigate('/login', { replace: true });
    } finally {
      setIsLoggingOut(false);
    }
  };

  const sidebarContent = (
    <Box
      sx={{
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        bgcolor: brandColors.charcoal,
        color: brandColors.white,
      }}
    >
      <Box
        sx={{
          px: 2.5,
          py: 2.25,
          borderBottom: '1px solid rgba(229, 221, 237, 0.1)',
        }}
      >
        <Stack direction="row" alignItems="center" spacing={1.25}>
          <Box
            sx={{
              width: 32,
              height: 32,
              borderRadius: 1.5,
              bgcolor: brandColors.deepPlum,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: 700,
              fontSize: '0.875rem',
              color: brandColors.lightLavender,
            }}
          >
            AS
          </Box>
          <Box>
            <Typography
              variant="subtitle1"
              sx={{ fontWeight: 700, color: brandColors.white, lineHeight: 1.2 }}
            >
              {APP_CONFIG.appName}
            </Typography>
            <Typography variant="caption" sx={{ color: brandColors.mutedLilac }}>
              Sales CRM
            </Typography>
          </Box>
        </Stack>
      </Box>

      <Box sx={{ flex: 1, overflowY: 'auto', px: 1.25, py: 2 }}>
        <Typography
          variant="caption"
          sx={{
            px: 1.25,
            mb: 1,
            display: 'block',
            color: 'rgba(195, 166, 198, 0.72)',
            fontWeight: 600,
            letterSpacing: '0.06em',
            textTransform: 'uppercase',
          }}
        >
          Workspace
        </Typography>
        <List disablePadding>
          {visibleNavItems.map((item) => {
            const Icon = item.icon;
            const isSelected =
              location.pathname === item.path ||
              location.pathname.startsWith(`${item.path}/`);
            return (
              <ListItem key={item.key} disablePadding sx={{ mb: 0.5 }}>
                <ListItemButton
                  selected={isSelected}
                  onClick={() => handleNavigate(item.path)}
                  sx={{
                    borderRadius: 2,
                    px: 1.125,
                    py: 1,
                    color: isSelected
                      ? brandColors.white
                      : 'rgba(229, 221, 237, 0.78)',
                    bgcolor: isSelected ? brandColors.deepPlum : 'transparent',
                    '&.Mui-selected': {
                      bgcolor: brandColors.deepPlum,
                      color: brandColors.white,
                      '&:hover': {
                        bgcolor: brandColors.deepPlumLight,
                      },
                    },
                    '&:hover': {
                      bgcolor: 'rgba(195, 166, 198, 0.1)',
                      color: brandColors.white,
                    },
                  }}
                >
                  <ListItemIcon
                    sx={{
                      minWidth: 28,
                      color: isSelected
                        ? brandColors.lightLavender
                        : brandColors.mutedLilac,
                    }}
                  >
                    <Icon fontSize="small" />
                  </ListItemIcon>
                  <ListItemText
                    primary={item.label}
                    sx={{ my: 0, mr: 0.75 }}
                    primaryTypographyProps={{
                      variant: 'body2',
                      fontSize: '0.84375rem',
                      fontWeight: isSelected ? 600 : 500,
                      noWrap: true,
                    }}
                  />
                  {item.status === 'placeholder' && (
                    <Chip
                      label={item.phaseLabel}
                      size="small"
                      sx={{
                        height: 20,
                        flexShrink: 0,
                        fontSize: '0.6875rem',
                        bgcolor: 'rgba(229, 221, 237, 0.12)',
                        color: brandColors.mutedLilac,
                        '& .MuiChip-label': {
                          px: 0.875,
                        },
                      }}
                    />
                  )}
                </ListItemButton>
              </ListItem>
            );
          })}
        </List>
      </Box>

      <Divider sx={{ borderColor: 'rgba(229, 221, 237, 0.1)' }} />
      <Box sx={{ p: 2 }}>
        <Typography variant="caption" sx={{ color: 'rgba(195, 166, 198, 0.75)' }}>
          Signed in as{' '}
          <Box component="span" sx={{ color: brandColors.lightLavender, fontWeight: 600 }}>
            {formatRoleLabel(user?.role)}
          </Box>
        </Typography>
      </Box>
    </Box>
  );

  return (
    <Box sx={{ display: 'flex', minHeight: '100vh', bgcolor: 'background.default' }}>
      <Box
        component="nav"
        aria-label="CRM Navigation"
        sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}
      >
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{
            display: { xs: 'block', md: 'none' },
            '& .MuiDrawer-paper': {
              width: DRAWER_WIDTH,
              boxSizing: 'border-box',
              borderRight: 'none',
            },
          }}
        >
          {sidebarContent}
        </Drawer>
        <Drawer
          variant="permanent"
          open
          sx={{
            display: { xs: 'none', md: 'block' },
            '& .MuiDrawer-paper': {
              width: DRAWER_WIDTH,
              boxSizing: 'border-box',
              borderRight: 'none',
            },
          }}
        >
          {sidebarContent}
        </Drawer>
      </Box>

      <Box
        sx={{
          flexGrow: 1,
          display: 'flex',
          flexDirection: 'column',
          minWidth: 0,
        }}
      >
        <AppBar
          position="sticky"
          color="inherit"
          elevation={0}
          sx={{
            bgcolor: 'background.paper',
            borderBottom: '1px solid',
            borderColor: 'divider',
          }}
        >
          <Toolbar sx={{ justifyContent: 'space-between', px: { xs: 2, sm: 3 } }}>
            <Stack direction="row" alignItems="center" spacing={1.5}>
              <IconButton
                color="inherit"
                aria-label="Open navigation menu"
                edge="start"
                onClick={() => setMobileOpen((prev) => !prev)}
                sx={{ display: { md: 'none' } }}
              >
                <MenuIcon />
              </IconButton>
              <Box>
                <Typography variant="caption" color="text.secondary" display="block">
                  {APP_CONFIG.appName} / {currentNav.label}
                </Typography>
                <Typography variant="h6" color="text.primary">
                  {currentNav.label}
                </Typography>
              </Box>
            </Stack>

            <Box>
              <ButtonBase
                id="user-profile-button"
                aria-label="User profile menu"
                aria-controls={profileMenuOpen ? 'user-profile-menu' : undefined}
                aria-haspopup="true"
                aria-expanded={profileMenuOpen ? 'true' : undefined}
                onClick={handleProfileMenuOpen}
                disabled={isLoggingOut}
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 1.25,
                  px: { xs: 1, sm: 1.5 },
                  py: 0.625,
                  borderRadius: 2,
                  bgcolor: profileMenuOpen ? brandColors.lightLavender : 'background.default',
                  border: '1px solid',
                  borderColor: profileMenuOpen ? brandColors.deepPlum : 'divider',
                  textAlign: 'left',
                  transition: 'border-color 150ms ease, background-color 150ms ease',
                  '&:hover': {
                    borderColor: brandColors.deepPlum,
                    bgcolor: 'rgba(229, 221, 237, 0.45)',
                  },
                }}
              >
                <Avatar
                  sx={{
                    width: 32,
                    height: 32,
                    bgcolor: brandColors.deepPlum,
                    color: brandColors.white,
                    fontSize: '0.75rem',
                    fontWeight: 700,
                  }}
                >
                  {getInitials(user?.full_name)}
                </Avatar>
                <Box sx={{ display: { xs: 'none', sm: 'block' }, maxWidth: 180 }}>
                  <Typography variant="body2" fontWeight={600} lineHeight={1.2} noWrap>
                    {user?.full_name || 'Team Member'}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" lineHeight={1.2} noWrap>
                    {formatRoleLabel(user?.role)}
                  </Typography>
                </Box>
                <KeyboardArrowDownRoundedIcon
                  fontSize="small"
                  sx={{
                    color: 'text.secondary',
                    transform: profileMenuOpen ? 'rotate(180deg)' : 'rotate(0deg)',
                    transition: 'transform 150ms ease',
                  }}
                />
              </ButtonBase>

              <Menu
                id="user-profile-menu"
                anchorEl={profileAnchorEl}
                open={profileMenuOpen}
                onClose={handleProfileMenuClose}
                anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
                transformOrigin={{ vertical: 'top', horizontal: 'right' }}
                slotProps={{
                  paper: {
                    elevation: 0,
                    sx: {
                      mt: 1,
                      minWidth: 268,
                      maxWidth: 320,
                      borderRadius: 2,
                      border: `1px solid ${brandColors.borderSubtle}`,
                      boxShadow: '0 10px 28px rgba(8, 5, 4, 0.1)',
                      overflow: 'visible',
                    },
                  },
                }}
              >
                <Box sx={{ px: 2, py: 1.5 }}>
                  <Stack direction="row" spacing={1.5} alignItems="center">
                    <Avatar
                      sx={{
                        width: 40,
                        height: 40,
                        bgcolor: brandColors.deepPlum,
                        color: brandColors.white,
                        fontSize: '0.875rem',
                        fontWeight: 700,
                      }}
                    >
                      {getInitials(user?.full_name)}
                    </Avatar>
                    <Box sx={{ minWidth: 0, flex: 1 }}>
                      <Typography variant="subtitle2" fontWeight={700} color="text.primary" noWrap>
                        {user?.full_name || 'Team Member'}
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block" noWrap>
                        {user?.email || 'No email available'}
                      </Typography>
                    </Box>
                  </Stack>

                  <Stack direction="row" alignItems="center" spacing={1} sx={{ mt: 1.25 }}>
                    <Chip
                      label={formatRoleLabel(user?.role)}
                      size="small"
                      sx={{
                        height: 22,
                        fontSize: '0.7rem',
                        fontWeight: 600,
                        bgcolor: brandColors.lightLavender,
                        color: brandColors.deepPlum,
                      }}
                    />
                    <Typography variant="caption" color="text.secondary">
                      Active session
                    </Typography>
                  </Stack>
                </Box>

                <Divider />

                <MenuItem onClick={handleProfileMenuClose} sx={{ py: 1.15, px: 2 }}>
                  <ListItemIcon sx={{ minWidth: 34, color: brandColors.deepPlum }}>
                    <PersonOutlineOutlinedIcon fontSize="small" />
                  </ListItemIcon>
                  <ListItemText
                    primary="Profile Information"
                    secondary={`Role: ${formatRoleLabel(user?.role)}`}
                    primaryTypographyProps={{ variant: 'body2', fontWeight: 600 }}
                    secondaryTypographyProps={{ variant: 'caption' }}
                  />
                </MenuItem>

                <Divider />

                <MenuItem
                  onClick={handleLogout}
                  disabled={isLoggingOut}
                  sx={{
                    py: 1.15,
                    px: 2,
                    color: brandColors.mutedRed,
                    '&:hover': {
                      bgcolor: 'rgba(178, 71, 80, 0.08)',
                    },
                  }}
                >
                  <ListItemIcon sx={{ minWidth: 34, color: 'inherit' }}>
                    <LogoutOutlinedIcon fontSize="small" />
                  </ListItemIcon>
                  <ListItemText
                    primary={isLoggingOut ? 'Signing out...' : 'Sign out'}
                    primaryTypographyProps={{ variant: 'body2', fontWeight: 600 }}
                  />
                </MenuItem>
              </Menu>
            </Box>
          </Toolbar>
        </AppBar>

        <Box
          component="main"
          sx={{
            flexGrow: 1,
            p: { xs: 2, sm: 3, md: 3.5 },
            maxWidth: 1440,
            width: '100%',
            mx: 'auto',
          }}
        >
          <Outlet />
        </Box>
      </Box>
    </Box>
  );
}
