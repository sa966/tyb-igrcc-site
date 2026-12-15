import type { MyAccess } from "@/api/agents/access";

/**
 * Which console pages a user may open. The API decides (GET /access/me/):
 * each role grants view or manage on resources, and each resource names its
 * page. This file only matches a pathname to a resource -- the API enforces
 * the same permissions on every endpoint behind the page.
 *
 * `dev` accounts are club staff (the API's STAFF_ROLES); golfers and guests
 * get no console access at all and are rejected at login.
 */

export type ConsoleRole = "admin" | "staff" | "marshal" | "starter";

/** Pages that aren't a resource of their own: any of these grants them. */
const EXTRA_PAGES: Record<string, readonly string[]> = {
  "/scoreboard": ["rounds", "tournaments", "marshal"],
};
/** Admin-only pages (role management). */
const ADMIN_PAGES = ["/roles"];

function underPath(pathname: string, path: string): boolean {
  return pathname === path || pathname.startsWith(`${path}/`);
}

/** The resource a page belongs to: the longest matching resource path. */
export function resourceForPath(access: MyAccess, pathname: string): string | null {
  let best: { key: string; len: number } | null = null;
  for (const r of access.resources) {
    if (r.path && underPath(pathname, r.path) && (!best || r.path.length > best.len)) {
      best = { key: r.key, len: r.path.length };
    }
  }
  return best?.key ?? null;
}

export function canAccessRoute(access: MyAccess | null | undefined, pathname: string): boolean {
  if (!access) return false;
  if (access.is_admin) return true;
  if (ADMIN_PAGES.some((p) => underPath(pathname, p))) return false;
  const extra = Object.entries(EXTRA_PAGES).find(([p]) => underPath(pathname, p));
  if (extra) return extra[1].some((key) => Boolean(access.permissions[key]));
  const key = resourceForPath(access, pathname);
  return key ? Boolean(access.permissions[key]) : false;
}

/** Whether the user may change things on this resource (not just view). */
export function canManage(access: MyAccess | null | undefined, resource: string): boolean {
  return Boolean(access && (access.is_admin || access.permissions[resource] === "manage"));
}

/** First page the user may open: the dashboard for admins, else the first
 *  permitted resource in sidebar order. Starters use their own portal. */
export function homeRouteFor(accountType: string | null | undefined, access?: MyAccess | null): string | null {
  if (normalizeRole(accountType) === "starter") return "/starter-portal";
  if (!access) return null;
  if (access.is_admin) return "/dashboard";
  const first = access.resources.find((r) => r.path && access.permissions[r.key]);
  return first?.path ?? null;
}

export const NON_STAFF_LOGIN_MESSAGE =
  "This console is for club staff. Use the TYB Golf app.";

/** Account types the console treats as a given console role. */
const ROLE_ALIASES: Record<string, ConsoleRole> = {
  dev: "staff",
};

export function normalizeRole(accountType: string | null | undefined): ConsoleRole | null {
  const role = (accountType ?? "").trim().toLowerCase();
  if (role === "admin" || role === "staff" || role === "marshal" || role === "starter") {
    return role;
  }
  return ROLE_ALIASES[role] ?? null;
}

export function isAdminRole(accountType: string | null | undefined): boolean {
  return normalizeRole(accountType) === "admin";
}

/** Whether this account type may sign in to the console at all. */
export function isConsoleRole(accountType: string | null | undefined): boolean {
  return normalizeRole(accountType) !== null;
}

/**
 * Validate a post-login redirect target: only same-origin absolute paths
 * ("/x"), never protocol-relative ("//evil.com") or backslash tricks.
 */
export function safeRedirectPath(value: string | null | undefined): string | null {
  if (!value) return null;
  // Control characters (tab/newline are stripped by URL parsers, turning
  // "/\t/evil.com" into "//evil.com") and backslashes (browsers read "\"
  // as "/") are never legitimate in an in-app path.
  if (/[\u0000-\u001f\u007f\\]/.test(value)) return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  // Resolve against a fixed origin and require it to stay there.
  const base = "https://tyb.invalid";
  let url: URL;
  try {
    url = new URL(value, base);
  } catch {
    return null;
  }
  if (url.origin !== base || !url.pathname.startsWith("/") || url.pathname.startsWith("//")) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}
