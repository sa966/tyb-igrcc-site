import { Platform } from "react-native";
import type { GoogleSignin as GoogleSigninType } from "@react-native-google-signin/google-signin";
import { getGoogleConfig } from "./remote-config";
import { describeError } from "./errors";

// Native Google Sign-In (Credential Manager on Android, native SDK on iOS)
// instead of expo-auth-session's browser-based OAuth code flow. The browser
// flow requires "Custom URI scheme" to be explicitly enabled per-Android-
// OAuth-client in Google Cloud Console, and even with that on, the redirect
// back from Chrome into the app was unreliable. Two other apps on this same
// Google Cloud project (golfng's Flutter google_sign_in, theragist's
// @react-native-google-signin/google-signin) already use the native SDK
// path and don't hit either problem — this mirrors that approach.

// @react-native-google-signin/google-signin's JS wrapper calls
// `TurboModuleRegistry.getEnforcing('RNGoogleSignin')` at import time (see
// node_modules/@react-native-google-signin/google-signin/lib/module/spec/
// NativeGoogleSignin.js) — `getEnforcing` throws synchronously if the
// native module isn't linked into the binary currently running the JS.
// This file is imported (transitively, via a static `import`) by
// welcome.tsx, login.tsx and register.tsx, all three of which Expo Router
// eagerly evaluates at app boot to build its route table — regardless of
// which screen the user actually lands on. That means an OTA update
// shipping this import to a native binary built before this dependency was
// added crashes every launch, immediately, before any screen renders. A
// lazy `require()` inside try/catch degrades to "unavailable" instead.
let mod: typeof GoogleSigninType | null = null;
let loadAttempted = false;

function load(): typeof GoogleSigninType | null {
  if (loadAttempted) return mod;
  loadAttempted = true;
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    mod = require("@react-native-google-signin/google-signin").GoogleSignin;
  } catch {
    mod = null;
  }
  return mod;
}

let configured = false;

function configureOnce(GoogleSignin: typeof GoogleSigninType) {
  if (configured) return;
  const { webClientId, iosClientId } = getGoogleConfig();
  GoogleSignin.configure({
    // aud claim the backend verifies the ID token against — same role
    // `webClientId` already played for the old expo-auth-session flow.
    webClientId,
    ...(Platform.OS === "ios" && iosClientId ? { iosClientId } : {}),
    offlineAccess: false,
  });
  configured = true;
}

async function forgetGoogleAccount(GoogleSignin: typeof GoogleSigninType) {
  try {
    await GoogleSignin.signOut();
  } catch {
    // Nothing cached, or the SDK isn't ready — signIn() will prompt anyway.
  }
}

/** Called on TYB logout so the Google session doesn't outlive the app's. */
export async function signOutOfGoogle(): Promise<void> {
  const GoogleSignin = load();
  if (!GoogleSignin) return;
  configureOnce(GoogleSignin);
  await forgetGoogleAccount(GoogleSignin);
}

export type GoogleSignInResult =
  | { type: "success"; idToken: string }
  | { type: "cancel" }
  | { type: "error"; message: string };

export async function signInWithGoogle(): Promise<GoogleSignInResult> {
  const GoogleSignin = load();
  if (!GoogleSignin) {
    return { type: "error", message: "Google sign-in isn't available on this app version." };
  }
  configureOnce(GoogleSignin);
  try {
    if (Platform.OS === "android") {
      await GoogleSignin.hasPlayServices({ showPlayServicesUpdateDialog: true });
    }
    // The SDK remembers the last Google account and signIn() silently reuses
    // it, so after logging out of TYB the next "Continue with Google" went
    // straight back into the old account. Forgetting it first makes Google
    // show its account chooser every time (pick any account, or add one).
    await forgetGoogleAccount(GoogleSignin);
    const response = await GoogleSignin.signIn();
    if (response.type !== "success") return { type: "cancel" };
    const { idToken } = await GoogleSignin.getTokens();
    if (!idToken) return { type: "error", message: "Google sign-in didn't return a token." };
    return { type: "success", idToken };
  } catch (e) {
    return { type: "error", message: describeError(e) };
  }
}
