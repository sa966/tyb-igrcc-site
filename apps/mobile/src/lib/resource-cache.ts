import { useCallback, useState } from "react";

const cache = new Map<string, unknown>();

/** The signed-in account the cache belongs to. Keys are namespaced by it so
 *  one account's cached data (wallet, bookings, rounds…) can never seed
 *  another account's screens after a sign-out/sign-in on the same device. */
let scope = "anon";

/** Bind the cache to an account (null = signed out); switching accounts
 *  drops everything cached for the previous one. */
export function setResourceCacheScope(accountId: string | null) {
  const next = accountId ?? "anon";
  if (next === scope) return;
  cache.clear();
  scope = next;
}

/** Drop every cached value (sign-out / session expiry). */
export function clearResourceCache() {
  cache.clear();
  scope = "anon";
}

/**
 * Seeds state from the last successful value fetched under `key` (if any),
 * and keeps that value around for future callers. Screens in this app get
 * fully unmounted and remounted on every tab switch (RoleScreen navigates
 * tabs via `router.replace`, not a persistent tab navigator), so plain
 * `useState` resets to its initial value each time and flashes empty/default
 * data on screen while a silent background refetch is still in flight.
 * Two callers sharing the same `key` (e.g. wallet balance shown on both the
 * home and profile screens) also share the cached value, so whichever one
 * fetched most recently benefits the other immediately.
 */
export function useCachedResource<T>(key: string, initial: T): [T, (value: T) => void] {
  const scopedKey = `${scope}::${key}`;
  const [value, setValue] = useState<T>(() => (cache.has(scopedKey) ? (cache.get(scopedKey) as T) : initial));
  const setCached = useCallback(
    (next: T) => {
      cache.set(scopedKey, next);
      setValue(next);
    },
    [scopedKey],
  );
  return [value, setCached];
}
