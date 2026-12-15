/**
 * Timing and Duration Constants
 * All time-related values in milliseconds unless otherwise specified
 */

export const TIMING = {
  // Debounce delays
  SEARCH_DEBOUNCE: 300,
  INPUT_DEBOUNCE: 300,
  
  // Timeout durations
  TOKEN_REFRESH_TIMEOUT: 5000,
  BLOB_URL_CLEANUP: 1000,
  LINK_CLEANUP: 100,
  BLOB_URL_REVOKE_DELAY: 5000,
  
  // Animation durations
  TRANSITION_DURATION: 300,
  FADE_DURATION: 200,
  
  // Polling intervals
  REALTIME_UPDATE_INTERVAL: 30000, // 30 seconds
  DASHBOARD_REFRESH_INTERVAL: 60000, // 1 minute
  
  // Cookie expiration (in days)
  ACCESS_TOKEN_EXPIRES_DAYS: 7,
  REFRESH_TOKEN_EXPIRES_DAYS: 30,
  ACCOUNT_COOKIE_EXPIRES_DAYS: 7,
} as const;

/**
 * Upload progress thresholds
 */
export const UPLOAD_PROGRESS = {
  PROCESSING_THRESHOLD: 90,
  COMPLETE_THRESHOLD: 100,
} as const;
