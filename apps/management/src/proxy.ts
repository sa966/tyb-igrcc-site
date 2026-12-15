import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import {
  AUTH_ROUTES,
  PROTECTED_PREFIXES,
  ROUTES,
  QUERY_PARAMS,
  COOKIE_KEYS,
} from "@/constants";

/**
 * Requests to the starters subdomain are transparently served from the
 * /starter-portal route tree (a dedicated, starter-only experience) instead
 * of the main admin app -- without exposing /starter-portal in the URL.
 * Configure the subdomain via NEXT_PUBLIC_STARTER_HOST (e.g.
 * "starters.tybgolfclub.aiq.com.ng"); defaults to any host starting with
 * "starters." so local/staging subdomains work without extra config.
 *
 * Auth/role gating for the portal itself lives in
 * src/app/starter-portal/layout.tsx (client-side, since it needs the
 * decoded account to check accountType === "starter", not just token
 * presence) -- this only handles the host-based rewrite.
 */
// One host or a comma-separated list (old and new domains).
const STARTER_HOSTS = (process.env.NEXT_PUBLIC_STARTER_HOST ?? "")
  .split(",")
  .map((h) => h.trim().toLowerCase())
  .filter(Boolean);
const STARTER_PORTAL_PREFIX = "/starter-portal";

function isStarterHost(host: string): boolean {
  const normalizedHost = host.split(":")[0].toLowerCase();
  if (STARTER_HOSTS.length) {
    return STARTER_HOSTS.includes(normalizedHost);
  }
  return normalizedHost.startsWith("starters.");
}

function isStarterPortalPath(pathname: string): boolean {
  return (
    pathname === STARTER_PORTAL_PREFIX ||
    pathname.startsWith(`${STARTER_PORTAL_PREFIX}/`)
  );
}

// repository.<domain> and scoreboard.<domain> open their page at "/".
const SINGLE_PAGE_HOSTS: Record<string, string> = { repository: "/repository", scoreboard: "/scoreboard" };

function singlePageFor(host: string): string | undefined {
  return SINGLE_PAGE_HOSTS[host.split(":")[0].split(".")[0].toLowerCase()];
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const hasSession = Boolean(request.cookies.get(COOKIE_KEYS.SESSION)?.value);

  const host = request.headers.get("host") ?? "";
  const singlePage = singlePageFor(host);
  if (singlePage && (pathname === "/" || (singlePage === "/repository" && pathname === "/gate"))) {
    const url = request.nextUrl.clone();
    url.pathname = pathname === "/" ? singlePage : `${singlePage}${pathname}`;
    return NextResponse.rewrite(url);
  }
  if (isStarterHost(host)) {
    if (isStarterPortalPath(pathname)) {
      return NextResponse.next();
    }
    const url = request.nextUrl.clone();
    url.pathname = `${STARTER_PORTAL_PREFIX}${pathname === "/" ? "" : pathname}`;
    return NextResponse.rewrite(url);
  }

  // /starter-portal manages its own auth/role gating client-side (see
  // src/app/starter-portal/layout.tsx) -- it's a separate route tree, not
  // one of the main app's cookie-gated PROTECTED_ROUTES, so skip that logic
  // for it entirely (also reachable directly on the main domain, not just
  // the starters subdomain, for local testing without DNS set up).
  if (isStarterPortalPath(pathname)) {
    return NextResponse.next();
  }

  const isAuthRoute = AUTH_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`),
  );
  const isProtectedRoute = PROTECTED_PREFIXES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`),
  );

  if (!hasSession && isProtectedRoute) {
    const redirectUrl = request.nextUrl.clone();
    redirectUrl.pathname = ROUTES.LOGIN;
    redirectUrl.search = "";
    redirectUrl.searchParams.set(
      QUERY_PARAMS.REDIRECT_TO,
      `${pathname}${request.nextUrl.search}` || ROUTES.DASHBOARD,
    );
    return NextResponse.redirect(redirectUrl);
  }

  if (hasSession && isAuthRoute) {
    const redirectUrl = request.nextUrl.clone();
    redirectUrl.pathname = ROUTES.DASHBOARD;
    redirectUrl.searchParams.delete(QUERY_PARAMS.REDIRECT_TO);
    return NextResponse.redirect(redirectUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/((?!api|_next|favicon.ico|.*\\.).*)"],
};
