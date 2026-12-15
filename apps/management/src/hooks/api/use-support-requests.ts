import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getSupportRequest,
  getSupportRequests,
  replyToSupportRequest,
  updateSupportRequest,
} from "@/api/agents/support";
import type { SupportListParams, SupportStatus } from "@/api/schemas/support.schema";

const QUERY_BASE = ["management", "support-requests"] as const;

export const useSupportRequests = (params: SupportListParams) =>
  useQuery({
    queryKey: [...QUERY_BASE, "list", params],
    queryFn: () => getSupportRequests(params),
    placeholderData: keepPreviousData,
  });

export const useSupportRequest = (id: string) =>
  useQuery({
    queryKey: [...QUERY_BASE, "detail", id],
    queryFn: () => getSupportRequest(id),
    enabled: Boolean(id),
  });

/** Open count for the sidebar badge; polled so new requests show up. */
export const useOpenSupportCount = (enabled: boolean) =>
  useQuery({
    queryKey: [...QUERY_BASE, "open-count"],
    queryFn: async () => (await getSupportRequests({ status: "open", page: 1, pageSize: 1 })).counts.open,
    enabled,
    refetchInterval: 60_000,
    retry: false,
  });

const useInvalidateSupport = () => {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: QUERY_BASE });
};

export const useReplyToSupportRequest = () => {
  const invalidate = useInvalidateSupport();
  return useMutation<void, Error, { id: string; body: string; status?: SupportStatus }>({
    mutationFn: ({ id, body, status }) => replyToSupportRequest(id, { body, status }),
    onSuccess: invalidate,
  });
};

export const useUpdateSupportStatus = () => {
  const invalidate = useInvalidateSupport();
  return useMutation<void, Error, { id: string; status: SupportStatus }>({
    mutationFn: ({ id, status }) => updateSupportRequest(id, { status }),
    onSuccess: invalidate,
  });
};
