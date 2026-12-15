import React, { useEffect, useReducer } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { appConfig } from "@tyb/config";

const CACHE_KEY = "tyb.remote_config.v1";
const TIMEOUT_MS = 6000;

export interface RemoteGoogleConfig {
  webClientId?: string;
  androidClientId?: string;
  iosClientId?: string;
}

/** Update policy set in admin System Settings -> App Updates. */
export interface RemoteAppUpdateConfig {
  /** Lowest store version allowed ("1.2.0"); blank = no minimum. */
  minAndroidVersion: string;
  minIosVersion: string;
  androidStoreUrl: string;
  iosStoreUrl: string;
  message: string;
  /** Download published OTA updates in the background, used next launch. */
  forceOtaUpdates: boolean;
}

export interface RemotePublicConfig {
  paystackPublicKey?: string;
  google?: RemoteGoogleConfig;
  appleClientId?: string;
  appName?: string;
  supportEmail?: string;
  supportPhone?: string;
  supportWhatsapp?: string;
  websiteLink?: string;
  appUpdate?: RemoteAppUpdateConfig;
  /** Public website pages (admin-editable content). */
  privacyUrl?: string;
  termsUrl?: string;
  clubRulesUrl?: string;
  deleteAccountUrl?: string;
  /** Course rating / slope / par, for showing WHS course handicaps. */
  course?: CourseInfo;
}

export interface CourseInfo {
  courseRating: number;
  slopeRating: number;
  par: number;
}

/** WHS playing handicap, same formula as the server: index x slope / 113 +
 *  (rating - par), halved for 9 holes, times the allowance. A plus handicap
 *  is negative. */
export function playingHandicap(index: number, course: CourseInfo | undefined, allowancePct: number, nine = false): number {
  const c = course ?? { courseRating: 68, slopeRating: 118, par: 72 };
  let ch = (index * c.slopeRating) / 113 + (c.courseRating - c.par);
  if (nine) ch /= 2;
  const v = (ch * allowancePct) / 100;
  return Math.sign(v) * Math.round(Math.abs(v));
}

let cached: RemotePublicConfig | null = null;
let loaded = false;

function normalize(raw: unknown): RemotePublicConfig {
  const r = (raw ?? {}) as Record<string, unknown>;
  const g = (r.google ?? {}) as Record<string, unknown>;
  const u = r.app_update && typeof r.app_update === "object" ? (r.app_update as Record<string, unknown>) : null;
  const str = (v: unknown) => (typeof v === "string" ? v.trim() : "");
  return {
    paystackPublicKey:
      typeof r.paystack_public_key === "string" ? r.paystack_public_key : undefined,
    google: {
      webClientId: typeof g.web_client_id === "string" ? g.web_client_id : undefined,
      androidClientId:
        typeof g.android_client_id === "string" ? g.android_client_id : undefined,
      iosClientId: typeof g.ios_client_id === "string" ? g.ios_client_id : undefined,
    },
    appleClientId: typeof r.apple_client_id === "string" ? r.apple_client_id : undefined,
    appName: typeof r.app_name === "string" ? r.app_name : undefined,
    supportEmail: str(r.support_email) || undefined,
    supportPhone: str(r.support_phone) || undefined,
    supportWhatsapp: str(r.support_whatsapp) || undefined,
    websiteLink: typeof r.website_link === "string" ? r.website_link : undefined,
    privacyUrl: str(r.privacy_url) || undefined,
    termsUrl: str(r.terms_url) || undefined,
    clubRulesUrl: str(r.club_rules_url) || undefined,
    deleteAccountUrl: str(r.delete_account_url) || undefined,
    course:
      r.course && typeof r.course === "object"
        ? (() => {
            const c = r.course as Record<string, unknown>;
            const n = (v: unknown, d: number) => (Number.isFinite(Number(v)) && v !== null && v !== "" ? Number(v) : d);
            return { courseRating: n(c.course_rating, 68), slopeRating: n(c.slope_rating, 118), par: n(c.par, 72) };
          })()
        : undefined,
    appUpdate: u
      ? {
          minAndroidVersion: str(u.min_android_version),
          minIosVersion: str(u.min_ios_version),
          androidStoreUrl: str(u.android_store_url),
          iosStoreUrl: str(u.ios_store_url),
          message: str(u.message),
          // Opt-in: a missing/unknown field leaves updates to expo-updates' own launch check.
          forceOtaUpdates: u.force_ota_updates === true,
        }
      : undefined,
  };
}

/** Fetch the public config from the backend, caching the result locally. */
export async function loadRemoteConfig(): Promise<RemotePublicConfig> {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
    const res = await fetch(`${appConfig.apiUrl}/api/v1/config/public/`, {
      signal: controller.signal,
    });
    clearTimeout(timer);
    if (!res.ok) throw new Error(`config endpoint returned ${res.status}`);
    const json = (await res.json()) as Record<string, unknown>;
    cached = normalize(json?.data ?? json);
    await AsyncStorage.setItem(CACHE_KEY, JSON.stringify(cached)).catch(() => {});
  } catch {
    if (!cached) {
      const raw = await AsyncStorage.getItem(CACHE_KEY).catch(() => null);
      if (raw) {
        try {
          cached = JSON.parse(raw) as RemotePublicConfig;
        } catch {
          cached = {};
        }
      }
    }
  }
  loaded = true;
  return cached ?? {};
}

/** Latest known config (defaults applied by callers). */
export function getRemoteConfig(): RemotePublicConfig {
  return cached ?? {};
}

/** Google OAuth client IDs: remote config wins, built-in defaults as fallback. */
export function getGoogleConfig(): {
  clientId: string;
  androidClientId: string;
  iosClientId: string;
  webClientId: string;
  reversedClientId: string;
} {
  const g = cached?.google;
  const fallback = appConfig.google;
  const iosClientId = g?.iosClientId || fallback.iosClientId;
  return {
    clientId: iosClientId,
    androidClientId: g?.androidClientId || fallback.androidClientId,
    iosClientId,
    webClientId: g?.webClientId || fallback.webClientId,
    reversedClientId: fallback.reversedClientId,
    // No `responseType` override here: expo-auth-session's own platform-aware
    // default is ResponseType.Code for iOS/Android (installed apps) — Google
    // rejects the implicit/id_token flow for those client types with
    // "400: unsupported_response_type". The Code flow's authorization code is
    // exchanged manually via `exchangeCodeAsync` in each screen's
    // `continueWithGoogle` handler.
  };
}

export type LegalPage = "privacy" | "terms" | "clubRules";

const LEGAL_PATHS: Record<LegalPage, string> = {
  privacy: "/privacy",
  terms: "/terms",
  clubRules: "/club-rules",
};

/** URL of a public legal page: the server-built URL from the public config,
 *  else the website link (or API host — same host in staging/production)
 *  plus the page path. */
export function legalUrl(page: LegalPage): string {
  const c = cached ?? {};
  const fromConfig = page === "privacy" ? c.privacyUrl : page === "terms" ? c.termsUrl : c.clubRulesUrl;
  if (fromConfig) return fromConfig;
  const base = (c.websiteLink || appConfig.webUrl).replace(/\/+$/, "");
  return `${base}${LEGAL_PATHS[page]}`;
}

/** Paystack public key: remote config wins, built-in defaults as fallback. */
export function getPaystackPublicKey(): string {
  return cached?.paystackPublicKey || appConfig.paystackPublicKey;
}

/** Re-renders the consumer once the remote config has been fetched (or failed). */
export function useRemoteConfig(): RemotePublicConfig {
  const [, force] = useReducer((x: number) => x + 1, 0);
  useEffect(() => {
    if (!loaded) {
      loadRemoteConfig().then(force).catch(force);
    }
  }, []);
  return cached ?? {};
}
