/**
 * Validation Constants
 * Limits, ranges, and validation rules
 */

export const VALIDATION = {
  // String lengths
  MIN_PASSWORD_LENGTH: 8,
  MAX_PASSWORD_LENGTH: 128,
  MIN_NAME_LENGTH: 1,
  MAX_NAME_LENGTH: 255,
  MIN_EMAIL_LENGTH: 3,
  MAX_EMAIL_LENGTH: 254,
  
  // Numeric ranges
  MIN_DURATION_MONTHS: 1,
  MAX_DURATION_MONTHS: 120, // 10 years
  DEFAULT_DURATION_MONTHS: 12,
  
  // File upload
  MAX_FILE_SIZE_MB: 10,
  MAX_FILE_SIZE_BYTES: 10 * 1024 * 1024, // 10MB
  ALLOWED_FILE_TYPES: {
    IMAGE: ['image/jpeg', 'image/png', 'image/gif', 'image/webp'],
    DOCUMENT: ['application/pdf', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel'],
    EXCEL: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel'],
  },
  
  // Search
  MIN_SEARCH_LENGTH: 1,
  MAX_SEARCH_LENGTH: 255,
  
  // Year
  MIN_YEAR: 2000,
  MAX_YEAR: 2100,
  DEFAULT_YEAR: new Date().getFullYear(),
} as const;
