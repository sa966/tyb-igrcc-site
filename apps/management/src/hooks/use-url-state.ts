"use client";

import { useCallback, useMemo } from "react";
import { useSearchParams } from "next/navigation";

type Update<T> = T | ((previous: T) => T);

/**
 * A page filter kept in the URL (?key=value) so reloads, back/forward and shared
 * links keep it. Values equal to the fallback are left out of the URL.
 *
 * Writes go through history.replaceState, which Next keeps in sync with
 * useSearchParams: no server round-trip, and several setters called in one
 * handler (filter + reset page) each see the previous one's write.
 */
export function useUrlState<T extends string = string>(
  key: string,
  fallback: NoInfer<T>,
  allowed?: readonly NoInfer<T>[],
  historyMode: "replace" | "push" = "replace",
): [T, (update: Update<T>) => void] {
  const searchParams = useSearchParams();
  const read = useCallback(
    (raw: string | null): T => {
      if (raw === null || raw === "") return fallback;
      return allowed && !allowed.includes(raw as T) ? fallback : (raw as T);
    },
    [fallback, allowed],
  );
  const value = read(searchParams.get(key));

  const setValue = useCallback(
    (update: Update<T>) => {
      const params = new URLSearchParams(window.location.search);
      const next = typeof update === "function" ? update(read(params.get(key))) : update;
      if (next === fallback || next === "") params.delete(key);
      else params.set(key, next);
      const query = params.toString();
      const { pathname, search, hash } = window.location;
      const nextSearch = query ? `?${query}` : "";
      if (search === nextSearch) return;
      const href = `${pathname}${nextSearch}${hash}`;
      // null state: Next skips syncing calls that carry its own history state.
      if (historyMode === "push") window.history.pushState(null, "", href);
      else window.history.replaceState(null, "", href);
    },
    [key, fallback, read, historyMode],
  );

  return [value, setValue];
}

/** useUrlState for a positive whole number (page, page size). */
export function useUrlNumber(key: string, fallback: number): [number, (update: Update<number>) => void] {
  const [raw, setRaw] = useUrlState(key, String(fallback));
  const parsed = Number.parseInt(raw, 10);
  const value = Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
  const setValue = useCallback(
    (update: Update<number>) =>
      setRaw((previous) => {
        const current = Number.parseInt(previous, 10) || fallback;
        return String(typeof update === "function" ? update(current) : update);
      }),
    [setRaw, fallback],
  );
  return [value, setValue];
}

type Sorting = Array<{ id: string; desc: boolean }>;

const encodeSort = (s: Sorting) => (s[0] ? `${s[0].id}:${s[0].desc ? "desc" : "asc"}` : "");

/** A table's single-column sort in the URL as ?sort=column:asc|desc. */
export function useUrlSort(fallback: Sorting, key = "sort"): [Sorting, (sorting: Sorting) => void] {
  const [raw, setRaw] = useUrlState(key, encodeSort(fallback));
  const [id, dir] = raw.split(":");
  const value = useMemo(() => (id ? [{ id, desc: dir !== "asc" }] : []), [id, dir]);
  const setValue = useCallback((sorting: Sorting) => setRaw(encodeSort(sorting)), [setRaw]);
  return [value, setValue];
}
