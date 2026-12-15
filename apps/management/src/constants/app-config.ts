/**
 * Application Configuration
 * Core application settings and metadata
 */

import { APP_STRINGS } from './app-strings';
import { VERSION_STRING, BUILD_INFO } from './version';

export const APP_CONFIG = {
  // Application metadata
  name: 'TYB Management',
  displayName: APP_STRINGS.managementPortalName,
  version: VERSION_STRING,
  buildInfo: BUILD_INFO,
  
  // Organization information
  organization: {
    shortName: APP_STRINGS.organizationShortName,
    fullName: APP_STRINGS.organizationFullName,
  },
  
  // API configuration
  api: {
    baseUrl: process.env.NEXT_PUBLIC_API_BASE_URL || '',
    timeout: 30000, // 30 seconds
    retryAttempts: 3,
    retryDelay: 1000, // 1 second
  },
  
  // Feature flags
  features: {
    realtimeUpdates: true,
    analytics: process.env.NODE_ENV === 'production',
    errorReporting: process.env.NODE_ENV === 'production',
  },
  
  // Environment
  environment: process.env.NODE_ENV || 'development',
  isDevelopment: process.env.NODE_ENV === 'development',
  isProduction: process.env.NODE_ENV === 'production',
  isTest: process.env.NODE_ENV === 'test',
} as const;
