/**
 * Application Version Configuration
 * Follows Semantic Versioning (SemVer): MAJOR.MINOR.PATCH
 * 
 * MAJOR: Breaking changes
 * MINOR: New features (backward compatible)
 * PATCH: Bug fixes (backward compatible)
 * 
 * Build metadata and pre-release identifiers can be added:
 * - 1.0.0-alpha.1 (pre-release)
 * - 1.0.0+build.123 (build metadata)
 */

export const APP_VERSION = {
  major: 0,
  minor: 1,
  patch: 0,
  preRelease: undefined as string | undefined,
  build: undefined as string | undefined,
} as const;

/**
 * Get full version string
 * Format: MAJOR.MINOR.PATCH[-preRelease][+build]
 */
export const getVersionString = (): string => {
  const { major, minor, patch, preRelease, build } = APP_VERSION;
  let version = `${major}.${minor}.${patch}`;
  
  if (preRelease) {
    version += `-${preRelease}`;
  }
  
  if (build) {
    version += `+${build}`;
  }
  
  return version;
};

/**
 * Get version for display
 */
export const VERSION_STRING = getVersionString();

/**
 * Build information
 */
export const BUILD_INFO = {
  version: VERSION_STRING,
  buildDate: process.env.NEXT_PUBLIC_BUILD_DATE || new Date().toISOString(),
  buildNumber: process.env.NEXT_PUBLIC_BUILD_NUMBER || 'dev',
  gitCommit: process.env.NEXT_PUBLIC_GIT_COMMIT || 'unknown',
  gitBranch: process.env.NEXT_PUBLIC_GIT_BRANCH || 'unknown',
  environment: process.env.NODE_ENV || 'development',
} as const;
