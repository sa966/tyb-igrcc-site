import { AUTH_SCREENS, routeForSharedLink, setPendingSharedLink } from "../lib/app-links";
import { secureTokenStore } from "../lib/token-store";

/**
 * Maps shared web links (universal / App Links) and their tyb:// twins onto
 * app routes. Signed out, the link waits until sign-in (see app/index.tsx).
 */
export async function redirectSystemPath({ path }: { path: string; initial: boolean }): Promise<string> {
  try {
    const route = routeForSharedLink(path);
    if (!route || route === "/") return route ?? path;
    // Sign-in / sign-up screens open as they are.
    if (AUTH_SCREENS.includes(route.split("?")[0])) return route;
    const signedIn = !!(await secureTokenStore.getRefreshToken().catch(() => null));
    if (signedIn) return route;
    setPendingSharedLink(route);
    return "/";
  } catch {
    return "/";
  }
}
