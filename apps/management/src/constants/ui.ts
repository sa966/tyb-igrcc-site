/**
 * UI Constants
 * Design system values, colors, spacing, and styling constants
 */

export const UI = {
  // Colors (from app-strings.ts)
  COLORS: {
    PRIMARY_GREEN: '#2D5016',
    LIGHT_GREEN: '#4A7C2C',
    ACCENT_GREEN: '#6BA83A',
    SOFT_GREEN: '#E8F5E8',
    DEEP_EMERALD: '#12300a',
    FOREST_GREEN: '#14300c',
    MUTED_GREEN: '#2d5016',
    BACKGROUND_GREEN: '#dfeee0',
    LIGHT_BACKGROUND: '#f6faf2',
  },
  
  // Border radius
  BORDER_RADIUS: {
    SM: '8px',
    MD: '14px',
    LG: '24px',
    XL: '26px',
    FULL: '9999px',
  },
  
  // Spacing
  SPACING: {
    XS: '0.25rem', // 4px
    SM: '0.5rem',  // 8px
    MD: '1rem',    // 16px
    LG: '1.5rem',  // 24px
    XL: '2rem',    // 32px
  },
  
  // Z-index layers
  Z_INDEX: {
    DROPDOWN: 1000,
    STICKY: 1020,
    FIXED: 1030,
    MODAL_BACKDROP: 1040,
    MODAL: 1050,
    POPOVER: 1060,
    TOOLTIP: 1070,
  },
  
  // Animation
  ANIMATION: {
    DURATION_FAST: 150,
    DURATION_NORMAL: 300,
    DURATION_SLOW: 500,
    EASING: 'ease-out',
  },
} as const;
