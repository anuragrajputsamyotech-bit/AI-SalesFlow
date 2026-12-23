import { brandColors } from './palette';

const components = {
  MuiCssBaseline: {
    styleOverrides: {
      body: {
        backgroundColor: brandColors.workspaceBg,
        color: brandColors.textPrimary,
        WebkitFontSmoothing: 'antialiased',
        MozOsxFontSmoothing: 'grayscale',
      },
    },
  },
  MuiCard: {
    defaultProps: {
      elevation: 0,
    },
    styleOverrides: {
      root: {
        borderRadius: 12,
        border: `1px solid ${brandColors.borderSubtle}`,
        backgroundColor: brandColors.white,
        boxShadow: '0 1px 3px rgba(8, 5, 4, 0.04)',
      },
    },
  },
  MuiPaper: {
    defaultProps: {
      elevation: 0,
    },
    styleOverrides: {
      rounded: {
        borderRadius: 12,
      },
    },
  },
  MuiButton: {
    defaultProps: {
      disableElevation: true,
    },
    styleOverrides: {
      root: {
        borderRadius: 8,
        paddingInline: 16,
        paddingBlock: 8,
      },
      sizeLarge: {
        paddingInline: 20,
        paddingBlock: 11,
        fontSize: '0.9375rem',
      },
      outlinedPrimary: {
        borderColor: brandColors.borderSubtle,
        '&:hover': {
          borderColor: brandColors.deepPlum,
          backgroundColor: 'rgba(81, 35, 75, 0.04)',
        },
      },
    },
  },
  MuiOutlinedInput: {
    styleOverrides: {
      root: {
        borderRadius: 8,
        backgroundColor: brandColors.white,
        '& .MuiOutlinedInput-notchedOutline': {
          borderColor: brandColors.borderSubtle,
        },
        '&:hover .MuiOutlinedInput-notchedOutline': {
          borderColor: brandColors.mutedLilac,
        },
        '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
          borderColor: brandColors.deepPlum,
          borderWidth: 1.5,
        },
      },
    },
  },
  MuiInputLabel: {
    styleOverrides: {
      root: {
        fontSize: '0.875rem',
      },
    },
  },
  MuiChip: {
    styleOverrides: {
      root: {
        borderRadius: 6,
        fontWeight: 600,
      },
    },
  },
  MuiAlert: {
    styleOverrides: {
      root: {
        borderRadius: 8,
      },
      standardError: {
        backgroundColor: 'rgba(178, 71, 80, 0.09)',
        color: brandColors.mutedRedDark,
        border: '1px solid rgba(178, 71, 80, 0.25)',
      },
    },
  },
};

export default components;
