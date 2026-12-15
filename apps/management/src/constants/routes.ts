/**
 * Application Routes Configuration
 * Centralized route definitions for navigation and middleware
 */

export const ROUTES = {
  // Public routes
  HOME: '/',
  LOGIN: '/login',
  FORGOT_PASSWORD: '/forgot-password',
  RESET_PASSWORD: '/reset-password',
  LOGOUT: '/logout',
  PRIVACY_POLICY: '/privacy',
  TERMS_AND_CONDITIONS: '/terms',
  CLUB_RULES: '/club-rules',
  DELETE_ACCOUNT: '/delete-account',
  REPOSITORY: '/repository',
  
  // Protected management routes
  DASHBOARD: '/dashboard',
  ACCOUNTS: '/accounts',
  TEE_TIMES: '/tee-times',
  STARTER: '/starter',
  PAYMENTS: '/payments',
  WALLET: '/wallet',
  MEMBERSHIPS: '/memberships',
  TOURNAMENTS: '/tournaments',
  ROUNDS: '/rounds',
  SCORECARDS: '/scorecards',
  MARSHAL: '/marshal',
  SETTINGS: '/settings',
  BROADCAST: '/broadcast',
  CLUB_NEWS: '/club-news',
  HANDICAP_REQUESTS: '/handicap-requests',
  SUPPORT_REQUESTS: '/support-requests',
  NOTIFICATION_TEMPLATES: '/notification-templates',
  ACCOUNT_DELETIONS: '/account-deletions',
  LEGAL_PAGES: '/legal-pages',
  ROLES: '/roles',
} as const;

/**
 * Authentication routes (public, redirect if authenticated)
 */
export const AUTH_ROUTES = [
  ROUTES.LOGIN,
  ROUTES.FORGOT_PASSWORD,
  ROUTES.RESET_PASSWORD,
] as const;

/**
 * Protected routes (require authentication).
 *
 * Every top-level segment of the src/app/(management) route group. When you
 * add a page directory there, add it here too, or the proxy will let
 * cookie-less visitors load its shell.
 */
export const PROTECTED_ROUTES = [
  ROUTES.DASHBOARD,
  ROUTES.ACCOUNTS,
  ROUTES.TEE_TIMES,
  ROUTES.STARTER,
  ROUTES.PAYMENTS,
  ROUTES.WALLET,
  ROUTES.MEMBERSHIPS,
  ROUTES.TOURNAMENTS,
  ROUTES.ROUNDS,
  ROUTES.SCORECARDS,
  ROUTES.MARSHAL,
  ROUTES.SETTINGS,
  ROUTES.BROADCAST,
  ROUTES.CLUB_NEWS,
  ROUTES.HANDICAP_REQUESTS,
  ROUTES.SUPPORT_REQUESTS,
  ROUTES.NOTIFICATION_TEMPLATES,
  ROUTES.ACCOUNT_DELETIONS,
  ROUTES.LEGAL_PAGES,
  ROUTES.ROLES,
] as const;

/**
 * Route prefixes for middleware matching
 */
export const PROTECTED_PREFIXES = PROTECTED_ROUTES;
