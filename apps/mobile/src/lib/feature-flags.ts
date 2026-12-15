import { useSyncExternalStore } from "react";
import { AppState, Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Application from "expo-application";
import { dialog } from "@tyb/ui-native";
import { client } from "./client";

/** Feature flags from admin System Settings -> Feature flags. The server
 *  decides per phone (rollout %, variants, platforms, app version, account
 *  types, named players) for every feature in its catalog, so this only
 *  fetches and caches the answer. */

/** The catalog's features and their defaults (keep in step with the API's
 *  src/services/feature_catalog.py). Used until the server has answered,
 *  e.g. first launch offline: existing features on, new ones off. */
export const FEATURE_DEFAULTS = {
  new_auth_screens: false,
  google_sign_in: true,
  apple_sign_in: true,
  guest_invitation_codes: true,
  whatsapp_support: false,
  home_wallet_card: true,
  home_quick_actions: true,
  home_live_scores: true,
  home_club_news: true,
  home_round_invitations: true,
  home_upcoming_tee_times: true,
  home_recent_rounds: true,
  home_tournaments: true,
  tee_time_booking: true,
  guest_invites: true,
  online_payments: true,
  wallet: true,
  rounds: true,
  stats: true,
  tournaments: true,
  tournament_scoreboard: true,
  club_news: true,
  notifications: true,
  support_requests: true,
  profile_editing: true,
  achievements: true,
  booking_history: true,
  transactions: true,
  membership: true,
  starter_desk: true,
  marshal_scoring: true,
  smart_booking_nudges: false,
  pidgin_notifications: false,
  background_updates: false,
  ui_revamp: false,
  annual_subscription_prompt: false,
} as const;

export type FeatureKey = keyof typeof FEATURE_DEFAULTS;

/** What players call each switchable feature, for "X is unavailable". */
export const FEATURE_NAMES: Record<FeatureKey, string> = {
  new_auth_screens: "The new sign-in screens",
  google_sign_in: "Google sign-in",
  apple_sign_in: "Apple sign-in",
  guest_invitation_codes: "Guest invitation codes",
  whatsapp_support: "WhatsApp support",
  home_wallet_card: "The wallet balance",
  home_quick_actions: "Quick actions",
  home_live_scores: "Live scores",
  home_club_news: "Club news",
  home_round_invitations: "Round invitations",
  home_upcoming_tee_times: "Upcoming tee times",
  home_recent_rounds: "Recent rounds",
  home_tournaments: "Tournaments",
  tee_time_booking: "Tee-time booking",
  guest_invites: "Inviting guests",
  online_payments: "Online payments",
  wallet: "The wallet",
  rounds: "Rounds and live scoring",
  stats: "Stats",
  tournaments: "Tournaments",
  tournament_scoreboard: "Live scoreboards",
  club_news: "Club news",
  notifications: "Notifications",
  support_requests: "Support requests",
  profile_editing: "Editing your profile",
  achievements: "Achievements",
  booking_history: "Booking history",
  transactions: "Transactions",
  membership: "Membership",
  starter_desk: "The starter desk",
  marshal_scoring: "Marshal scoring",
  smart_booking_nudges: "Smart booking reminders",
  pidgin_notifications: "Pidgin reminders",
  background_updates: "Background updates",
  ui_revamp: "The new app look",
  annual_subscription_prompt: "The annual subscription prompt",
};

const BUCKET_ID_KEY = "tyb.flag_bucket_id.v1";
const CACHE_KEY = "tyb.feature_flags.v1";
/** First launch with no cache: show the default (off) screens after this. */
const READY_TIMEOUT_MS = 2500;

export interface FlagResult {
  enabled: boolean;
  /** The A/B variant this phone is in, or null (flag off / no variants). */
  variant: string | null;
}

type FlagMap = Record<string, FlagResult>;

// Built once: useSyncExternalStore needs the same object back on every read.
const DEFAULT_RESULTS = Object.fromEntries(
  Object.entries(FEATURE_DEFAULTS).map(([key, enabled]) => [key, { enabled, variant: null }]),
) as Record<FeatureKey, FlagResult>;
let flags: FlagMap = {};
let ready = false;
let started = false;
let bucketId: string | null = null;
const listeners = new Set<() => void>();

function publish(next: FlagMap | null) {
  if (next) flags = next;
  ready = true;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** A random id kept for the life of the install (not the account), so a
 *  phone stays in the same group across sign-in and sign-out. */
async function getBucketId(): Promise<string> {
  if (bucketId) return bucketId;
  const stored = await AsyncStorage.getItem(BUCKET_ID_KEY).catch(() => null);
  if (stored && /^[a-z0-9]{8,64}$/.test(stored)) return (bucketId = stored);
  const fresh = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 14)}`.replace(/[^a-z0-9]/g, "");
  await AsyncStorage.setItem(BUCKET_ID_KEY, fresh).catch(() => {});
  return (bucketId = fresh);
}

/** Ask the server for this phone's flags (sends the sign-in token when
 *  there is one). Offline: keep what's cached. */
export async function refreshFeatureFlags(): Promise<void> {
  try {
    const res = await client().http.get("/config/flags/", {
      params: {
        bucket: await getBucketId(),
        platform: Platform.OS,
        app_version: Application.nativeApplicationVersion ?? "",
      },
    });
    const body = res.data as { data?: { flags?: FlagMap }; flags?: FlagMap };
    const next = body?.data?.flags ?? body?.flags ?? {};
    publish(next);
    await AsyncStorage.setItem(CACHE_KEY, JSON.stringify(next)).catch(() => {});
  } catch {
    if (!ready) publish(null);
  }
}

/** Once at startup: cached flags straight away, then a fresh copy, and again
 *  whenever the app comes back to the foreground. */
export function startFeatureFlags(): void {
  if (started) return;
  started = true;
  setTimeout(() => {
    if (!ready) publish(null);
  }, READY_TIMEOUT_MS);
  void AsyncStorage.getItem(CACHE_KEY)
    .then((raw) => {
      if (raw) publish(JSON.parse(raw) as FlagMap);
    })
    .catch(() => {})
    .finally(() => void refreshFeatureFlags());
  AppState.addEventListener("change", (state) => {
    if (state === "active") void refreshFeatureFlags();
  });
}

/** `const { enabled, variant } = useFeatureFlag("new_auth_screens")`. */
export function useFeatureFlag(key: FeatureKey): FlagResult {
  return useSyncExternalStore(subscribe, () => flags[key] ?? DEFAULT_RESULTS[key]);
}

/** Several features at once: `const on = useFeatures(); on("wallet")`. */
export function useFeatures(): (key: FeatureKey) => boolean {
  const map = useSyncExternalStore(subscribe, () => flags);
  return (key) => (map[key] ?? DEFAULT_RESULTS[key]).enabled;
}

/** The same answer outside React (event handlers, hooks' callbacks). */
export function isFeatureEnabled(key: FeatureKey): boolean {
  return (flags[key] ?? DEFAULT_RESULTS[key]).enabled;
}

export const UNAVAILABLE_MESSAGE =
  "The club has paused this for now. Please try again later, or contact the club if you need help.";

/** For an action that's switched off: tells the player and returns true. */
export function blockIfUnavailable(key: FeatureKey): boolean {
  if (isFeatureEnabled(key)) return false;
  dialog.alert(`${FEATURE_NAMES[key]} is temporarily unavailable`, UNAVAILABLE_MESSAGE);
  return true;
}

/** False until the cached or fresh flags are in (at most READY_TIMEOUT_MS). */
export function useFeatureFlagsReady(): boolean {
  return useSyncExternalStore(subscribe, () => ready);
}
