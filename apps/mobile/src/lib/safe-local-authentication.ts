import type * as LocalAuthenticationType from "expo-local-authentication";

/**
 * expo-local-authentication's JS wrapper calls `requireNativeModule(...)` at
 * import time (not lazily, not inside a function) — see
 * node_modules/expo-local-authentication/build/ExpoLocalAuthentication.js.
 * That means a plain `import * as LocalAuthentication from
 * "expo-local-authentication"` throws synchronously the instant this module
 * is evaluated if the native module isn't linked into the binary currently
 * running the JS — e.g. after an OTA update ships JS that assumes a native
 * module a not-yet-rebuilt native binary doesn't have. Three files
 * (auth-context.tsx, biometric-lock-overlay.tsx, biometric-prefs.ts) import
 * it at module scope and are all mounted unconditionally near the app root,
 * so that throw takes down the entire app on every launch, before any
 * screen renders — not just whichever screen would have used biometrics.
 *
 * Routing every consumer through this wrapper's `require()` (not a static
 * `import`) lets a native-module-linking mismatch degrade to "biometrics
 * unavailable" instead of crashing the app outright. Ship this fix via OTA
 * without waiting on a matching native rebuild; once a native build that
 * actually links the module ships, this starts resolving normally with no
 * further changes needed here.
 */
let mod: typeof LocalAuthenticationType | null = null;
let attempted = false;

function load(): typeof LocalAuthenticationType | null {
  if (attempted) return mod;
  attempted = true;
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    mod = require("expo-local-authentication");
  } catch {
    mod = null;
  }
  return mod;
}

export async function hasHardwareAsync(): Promise<boolean> {
  try {
    return (await load()?.hasHardwareAsync()) ?? false;
  } catch {
    return false;
  }
}

export async function isEnrolledAsync(): Promise<boolean> {
  try {
    return (await load()?.isEnrolledAsync()) ?? false;
  } catch {
    return false;
  }
}

export type SafeAuthResult = { success: true } | { success: false; error?: string };

export async function authenticateAsync(
  options: LocalAuthenticationType.LocalAuthenticationOptions,
): Promise<SafeAuthResult> {
  const lib = load();
  if (!lib) return { success: false, error: "unavailable" };
  try {
    const result = await lib.authenticateAsync(options);
    return result.success ? { success: true } : { success: false, error: result.error };
  } catch {
    return { success: false, error: "unavailable" };
  }
}
