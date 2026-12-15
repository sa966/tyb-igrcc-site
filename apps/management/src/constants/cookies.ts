/**
 * Cookie Names and Configuration
 * Centralized cookie management for authentication and session data
 */

export const COOKIE_KEYS = {
  // HttpOnly session cookie set by the API; only the Next server can read it.
  SESSION: 'tyb_session',
  ACCOUNT: 'me',
} as const;

export const COOKIE_CONFIG = {
  ACCOUNT: {
    expires: 7, // days
    sameSite: 'lax' as const,
  },
} as const;
