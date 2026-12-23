export const brandColors = {
  charcoal: '#080504',
  charcoalSurface: '#141013',
  deepPlum: '#51234B',
  deepPlumDark: '#3B1836',
  deepPlumLight: '#6B3464',
  lightLavender: '#E5DDED',
  workspaceBg: '#F7F5FA',
  mutedLilac: '#C3A6C6',
  mutedRed: '#B24750',
  mutedRedLight: '#D46A73',
  mutedRedDark: '#8E353D',
  white: '#FFFFFF',
  borderSubtle: '#E6DFEC',
  textPrimary: '#1A1419',
  textSecondary: '#5F545E',
};

const palette = {
  mode: 'light',
  primary: {
    main: brandColors.deepPlum,
    light: brandColors.deepPlumLight,
    dark: brandColors.deepPlumDark,
    contrastText: brandColors.white,
  },
  secondary: {
    main: brandColors.mutedLilac,
    light: brandColors.lightLavender,
    dark: '#9B7AA0',
    contrastText: brandColors.charcoal,
  },
  error: {
    main: brandColors.mutedRed,
    light: brandColors.mutedRedLight,
    dark: brandColors.mutedRedDark,
    contrastText: brandColors.white,
  },
  warning: {
    main: '#B7791F',
    light: '#F6E05E',
    dark: '#975A16',
    contrastText: brandColors.white,
  },
  success: {
    main: '#2E6F5E',
    light: '#4C9A86',
    dark: '#1E4D40',
    contrastText: brandColors.white,
  },
  info: {
    main: '#5A4A78',
    light: '#8472A5',
    dark: '#3D3154',
    contrastText: brandColors.white,
  },
  background: {
    default: brandColors.workspaceBg,
    paper: brandColors.white,
  },
  text: {
    primary: brandColors.textPrimary,
    secondary: brandColors.textSecondary,
  },
  divider: brandColors.borderSubtle,
  brand: brandColors,
};

export default palette;
