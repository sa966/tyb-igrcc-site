/**
 * TYB shared runtime configuration.
 *
 * Reads Expo public env vars at runtime (`EXPO_PUBLIC_*`). The mobile app and
 * api-client use these helpers instead of touching `process.env` directly.
 */

/** Best-guess default API host based on platform. */
function defaultApiUrl(): string {
  // Expo injects the global `process.env.EXPO_PUBLIC_*` at build time.
  const fromEnv =
    typeof process !== "undefined" ? process.env.EXPO_PUBLIC_API_URL : undefined;
  if (fromEnv) return fromEnv;
  const env = defaultEnv();
  switch (env) {
    case "production":
      return "https://api.tybigrcc.ng";
    case "staging":
      return "https://stg-admin.tybigrcc.ng";
    default:
      return "http://localhost:8000";
  }
}

/** The public website the app's share links point at. It stays on the legacy
 *  domain until a store build registering api.tybigrcc.ng as an app-link host
 *  (app.json) is installed widely; then set EXPO_PUBLIC_WEB_URL to the API host. */
function defaultWebUrl(): string {
  const fromEnv =
    typeof process !== "undefined" ? process.env.EXPO_PUBLIC_WEB_URL : undefined;
  if (fromEnv) return fromEnv;
  switch (defaultEnv()) {
    case "production":
      return "https://tybgolfclub.aiq.ng";
    case "staging":
      return "https://staging.tybgolfclub.aiq.ng";
    default:
      return defaultApiUrl();
  }
}

export type AppEnv = "dev" | "staging" | "production";

function defaultEnv(): AppEnv {
  const fromEnv =
    typeof process !== "undefined" ? process.env.EXPO_PUBLIC_APP_ENV : undefined;
  if (fromEnv === "staging" || fromEnv === "production") return fromEnv;
  return "dev";
}

function defaultWsUrl(): string {
  const fromEnv =
    typeof process !== "undefined" ? process.env.EXPO_PUBLIC_WS_URL : undefined;
  const base = fromEnv || defaultApiUrl().replace(/^http/, "ws");
  // The API only serves its WebSocket at /ws. A bare host is answered with a
  // 307 redirect by the web server, which fails the WS handshake, so realtime
  // never connects. Normalise so /ws is present exactly once whether the value
  // came from EXPO_PUBLIC_WS_URL or was derived from the API URL.
  return `${base.replace(/\/+$/, "").replace(/\/ws$/, "")}/ws`;
}

export const appConfig = {
  /** Backend REST base URL. */
  apiUrl: defaultApiUrl(),
  /** Backend WebSocket base URL. */
  wsUrl: defaultWsUrl(),
  /** Public website for shared links. */
  webUrl: defaultWebUrl(),
  /** Paystack public key for checkout. */
  paystackPublicKey:
    (typeof process !== "undefined"
      ? process.env.EXPO_PUBLIC_PAYSTACK_PUBLIC_KEY
      : undefined) ?? "",
  /** Runtime environment: dev | staging | production. */
  env: defaultEnv(),
  /** Google OAuth client IDs (Firebase project tyb-golf-1997f). */
  google: {
    /** serverClientId — the aud the backend verifies. */
    webClientId:
      "772562400666-dh63md87icl52v85gb2ja0kel9ci2b0a.apps.googleusercontent.com",
    /** Android build's registered Firebase client — not currently read by
     *  google-signin.ts (the RN library's ConfigureParams has no Android
     *  client-id slot; Android resolves via the installed cert's SHA-1
     *  against Firebase server-side, not anything passed from JS). Kept here
     *  for reference/parity with the iOS and web entries. */
    androidClientId:
      "772562400666-7udpmj1e2l4nnn0gvlseen57ru2n4ibo.apps.googleusercontent.com",
    /** iOS. */
    iosClientId:
      "772562400666-1fsuatdaqon4flp8n9at65v24f9heteh.apps.googleusercontent.com",
    /** Reversed iOS client id — registered as a URL scheme for the OAuth redirect. */
    reversedClientId:
      "com.googleusercontent.apps.772562400666-1fsuatdaqon4flp8n9at65v24f9heteh",
  },
  /** App-level defaults (kept in sync with backend system settings). */
  defaults: {
    maxPlayersPerTeeTime: 4,
    maxPlayersPerRound: 4,
    teeTimeIntervalMinutes: 15,
    currency: "NGN",
    currencySymbol: "₦",
  },
} as const;

export type AppConfig = typeof appConfig;

export function isDev(): boolean {
  return appConfig.env === "dev";
}

export function isStaging(): boolean {
  return appConfig.env === "staging";
}

export function isProduction(): boolean {
  return appConfig.env === "production";
}

/** Format a Naira amount, e.g. `₦18,000`. */
export function formatNaira(amount: number): string {
  return `${appConfig.defaults.currencySymbol}${amount.toLocaleString("en-NG")}`;
}
