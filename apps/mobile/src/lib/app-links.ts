import { appConfig } from "@tyb/config";

/**
 * Public web links the app shares, and the reverse mapping from those links
 * (opened as universal / App Links, or the web page's tyb:// fallback) to
 * in-app routes. The web app serves a page for each path with store buttons
 * for people without the app; keep the paths in sync with app.json and the
 * web app's src/lib/app-links.ts.
 */

// The legacy hosts stay recognised: links already shared point there.
const WEB_HOSTS = new Set([
  "tybgolfclub.aiq.ng",
  "staging.tybgolfclub.aiq.ng",
  "admin.tybigrcc.ng",
  "api.tybigrcc.ng",
  "repository.tybigrcc.ng",
  "scoreboard.tybigrcc.ng",
  "staging.tybigrcc.ng",
  "stg-admin.tybigrcc.ng",
]);

/** Shared links point at the public website (universal-link domain). */
export function webUrl(path: string): string {
  return `${appConfig.webUrl.replace(/\/+$/, "")}${path}`;
}

export const shareLinks = {
  achievement: (code: string) => webUrl(`/a/${encodeURIComponent(code)}`),
  roundFollow: (roundId: string) => webUrl(`/follow/${encodeURIComponent(roundId)}`),
  /** One player's scorecard on the web (with a link preview); opens the round's card in the app. */
  playerCard: (roundId: string, accountId: string) =>
    webUrl(`/follow/${encodeURIComponent(roundId)}?player=${encodeURIComponent(accountId)}`),
  eventBoard: (tournamentId: string) => webUrl(`/scoreboard?tournamentId=${encodeURIComponent(tournamentId)}`),
  news: (id: string) => webUrl(`/news/${encodeURIComponent(id)}`),
};

/** Splits an incoming URL into path + query when it's one of ours: an https
 *  link on a club host, a tyb:// link, or an already-relative path. */
function parse(url: string): { path: string; query: URLSearchParams; external: boolean } | null {
  const https = /^https?:\/\/([^/?#]+)([^?#]*)(\?[^#]*)?/i.exec(url);
  if (https) {
    if (!WEB_HOSTS.has(https[1].toLowerCase().replace(/:\d+$/, ""))) return null;
    return { path: https[2] || "/", query: new URLSearchParams(https[3] ?? ""), external: true };
  }
  const local = /^(?:tyb:\/*)?\/?([^?#]*)(\?[^#]*)?/i.exec(url);
  if (!local || /^[a-z][a-z0-9+.-]*:/i.test(url.replace(/^tyb:/i, ""))) return null;
  return { path: `/${local[1]}`, query: new URLSearchParams(local[2] ?? ""), external: false };
}

/**
 * In-app route for a shared link, or null when `url` isn't a share link (it
 * is then left to the router untouched). Unknown paths on a club host go home.
 */
export function routeForSharedLink(url: string): string | null {
  const link = parse(url);
  if (!link) return null;
  const [, first = "", second = ""] = link.path.replace(/\/+$/, "").split("/");
  const id = (() => {
    try {
      return decodeURIComponent(second);
    } catch {
      return "";
    }
  })();
  switch (first) {
    case "a":
      return "/player/profile";
    case "follow":
      return id ? `/player/round-detail?id=${encodeURIComponent(id)}` : "/";
    case "news":
      return id ? `/player/news-detail?id=${encodeURIComponent(id)}` : "/player/news";
    case "scoreboard": {
      const tournamentId = link.query.get("tournamentId");
      return tournamentId ? `/player/tournament-scoreboard?tournamentId=${encodeURIComponent(tournamentId)}` : "/player/tournaments";
    }
    case "app": {
      // Email buttons: /app?to=/player/membership. Only known screens.
      const to = link.query.get("to") ?? "/";
      return isAppScreen(to) ? to : "/";
    }
    default:
      return link.external ? "/" : null;
  }
}

/** Screens an /app?to= link may open: plain in-app paths under a known area. */
const APP_SCREEN_PREFIXES = ["/player", "/starter", "/marshal"];
export const AUTH_SCREENS = ["/login", "/register", "/activate"];

export function isAppScreen(path: string): boolean {
  if (!/^\/[A-Za-z0-9/_\-?=&.%]*$/.test(path) || path.startsWith("//")) return false;
  const bare = path.split("?")[0];
  return (
    bare === "/" ||
    AUTH_SCREENS.includes(bare) ||
    APP_SCREEN_PREFIXES.some((prefix) => bare === prefix || bare.startsWith(`${prefix}/`))
  );
}

/** A shared link opened while signed out, resumed once signed in. */
const PENDING_TTL_MS = 15 * 60 * 1000;
let pending: { route: string; at: number } | null = null;

export function setPendingSharedLink(route: string) {
  pending = { route, at: Date.now() };
}

export function peekPendingSharedLink(): string | null {
  if (pending && Date.now() - pending.at > PENDING_TTL_MS) pending = null;
  return pending?.route ?? null;
}

export function clearPendingSharedLink() {
  pending = null;
}
