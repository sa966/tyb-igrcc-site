import type { Metadata } from "next";

/**
 * Universal links / Android App Links for the TYB Golf mobile app, plus the
 * store links the public share pages fall back to when it isn't installed.
 */

export const IOS_APP_ID = "78KT5JNGBQ.com.tybigcc.aiq";
export const IOS_APP_STORE_ID = "6759898608";
export const ANDROID_PACKAGE = "com.tyb.igcc";
export const APP_SCHEME = "tyb";

// The app is only listed in the Nigeria storefront.
export const DEFAULT_IOS_STORE_URL = `https://apps.apple.com/ng/app/tyb-igrcc-golf-club/id${IOS_APP_STORE_ID}`;
export const DEFAULT_ANDROID_STORE_URL = `https://play.google.com/store/apps/details?id=${ANDROID_PACKAGE}`;

/** Upload-key certificate. Play App Signing re-signs with its own key, whose
 *  fingerprint goes in ANDROID_CERT_SHA256S (comma-separated) alongside it. */
const DEFAULT_ANDROID_CERT_SHA256S = [
  "4A:ED:B5:6B:95:F5:7C:A6:8B:33:A1:5B:17:81:AC:8D:61:57:B0:E0:89:3D:68:B8:8B:76:80:1E:29:55:66:8A",
];

export function androidCertFingerprints(): string[] {
  const fromEnv = (process.env.ANDROID_CERT_SHA256S ?? "")
    .split(",")
    .map((f) => f.trim().toUpperCase())
    .filter(Boolean);
  return fromEnv.length ? fromEnv : DEFAULT_ANDROID_CERT_SHA256S;
}

/** Web paths the app shares and opens in-app. Keep in sync with the mobile
 *  app's src/app/+native-intent.tsx and app.json intent filters. */
export const APP_LINK_PATHS = [
  { prefix: "/a/", aasa: "/a/*", component: "/a/*", comment: "Achievement" },
  { prefix: "/follow/", aasa: "/follow/*", component: "/follow/*", comment: "Round follow (spectator) board" },
  { prefix: "/news/", aasa: "/news/*", component: "/news/*", comment: "Club news / event" },
  { prefix: "/scoreboard", aasa: "/scoreboard", component: "/scoreboard", comment: "Tournament live leaderboard" },
  { prefix: "/app", aasa: "/app", component: "/app", comment: "Open the app on a screen (email buttons)" },
] as const;

/** Page path the app opens as a tournament's live leaderboard. */
export function boardPath(tournamentId: string): string {
  return tournamentId ? `/scoreboard?tournamentId=${encodeURIComponent(tournamentId)}` : "/scoreboard";
}

export type StoreLinks = { ios: string; android: string };

const API_BASE = process.env.API_INTERNAL_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "";

/** Store URLs from the admin "App Updates" settings (public app config),
 *  falling back to the known listings when a value is unset. */
export async function getStoreLinks(): Promise<StoreLinks> {
  let ios = "";
  let android = "";
  if (API_BASE) {
    try {
      const res = await fetch(`${API_BASE.replace(/\/+$/, "")}/config/public/`, {
        next: { revalidate: 600 },
        signal: AbortSignal.timeout(4000),
      });
      if (res.ok) {
        const json = (await res.json()) as {
          data?: { app_update?: { ios_store_url?: string | null; android_store_url?: string | null } | null };
        };
        ios = json.data?.app_update?.ios_store_url?.trim() ?? "";
        android = json.data?.app_update?.android_store_url?.trim() ?? "";
      }
    } catch {
      // fall back to the defaults
    }
  }
  return { ios: ios || DEFAULT_IOS_STORE_URL, android: android || DEFAULT_ANDROID_STORE_URL };
}

/** iOS Safari's Smart App Banner, opening the app on this same path. */
export function smartAppBanner(path: string): Metadata["other"] {
  return { "apple-itunes-app": `app-id=${IOS_APP_STORE_ID}, app-argument=${APP_SCHEME}://${path.replace(/^\/+/, "")}` };
}

/** Scannable QR images (SVG data URIs) for both store links; server-only. */
export async function storeQrCodes(stores: StoreLinks): Promise<StoreLinks> {
  const { toString } = await import("qrcode");
  const svg = (url: string) =>
    toString(url, { type: "svg", margin: 0, errorCorrectionLevel: "M" }).then(
      (markup) => `data:image/svg+xml;utf8,${encodeURIComponent(markup)}`,
    );
  const [ios, android] = await Promise.all([svg(stores.ios), svg(stores.android)]);
  return { ios, android };
}
