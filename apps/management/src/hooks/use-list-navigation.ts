"use client";

import { useCallback } from "react";
import { useSearchParams } from "next/navigation";
import { safeRedirectPath } from "@/lib/roles";

const RETURN_PARAM = "returnTo";

export function withListReturn(path: string, listHref: string) {
  return listHref.includes("?") ? `${path}?${new URLSearchParams({ [RETURN_PARAM]: listHref })}` : path;
}

export function useListDetailHref(listPath: string) {
  const search = useSearchParams().toString();
  return useCallback(
    (path: string) => withListReturn(path, search ? `${listPath}?${search}` : listPath),
    [listPath, search],
  );
}

export function useListReturnHref(listPath: string) {
  const candidate = safeRedirectPath(useSearchParams().get(RETURN_PARAM));
  // Only accept the matching list route with query filters. Direct links have a safe fallback.
  return candidate?.startsWith(`${listPath}?`) ? candidate : listPath;
}
