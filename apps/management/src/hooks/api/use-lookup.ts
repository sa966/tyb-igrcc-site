import { useQuery } from "@tanstack/react-query";

import { getLookup, type LookupResource } from "@/api/agents/lookup";

const LOOKUP_QUERY_KEY = ["management", "lookup"] as const;

export const useLookup = <T extends LookupResource>(
  resource: T,
  params?: Record<string, unknown>,
  options?: { enabled?: boolean; staleTime?: number },
) => {
  const serializedParams = params ? JSON.stringify(params) : "default";

  return useQuery({
    queryKey: [...LOOKUP_QUERY_KEY, resource, serializedParams],
    queryFn: () => getLookup(resource, params),
    enabled: options?.enabled ?? true,
    staleTime: options?.staleTime,
  });
};
