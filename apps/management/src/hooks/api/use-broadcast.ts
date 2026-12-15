import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  broadcastClubNews,
  getBroadcastAudience,
  getBroadcastHistory,
  linkMembershipByStaff,
} from "@/api/agents/broadcast";
import type {
  BroadcastRequest,
  BroadcastResponse,
  MembershipLinkRequest,
  MembershipLinkResponse,
} from "@/api/schemas/broadcast.schema";

const ACCOUNTS_QUERY_BASE = ["management", "accounts"] as const;
const BROADCAST_QUERY_BASE = ["management", "broadcast"] as const;

/**
 * Accurate recipient count for a given targeting, shown live as the admin
 * adjusts audience filters before sending.
 */
export const useBroadcastAudience = (accountTypes?: string[]) => {
  const key = accountTypes?.length ? [...accountTypes].sort().join(",") : "all";
  return useQuery({
    queryKey: [...BROADCAST_QUERY_BASE, "audience", key],
    staleTime: 60_000,
    retry: 1,
    queryFn: () => getBroadcastAudience(accountTypes),
  });
};

/** Broadcast send history, newest first. */
export const useBroadcastHistory = () => {
  return useQuery({
    queryKey: [...BROADCAST_QUERY_BASE, "history"],
    queryFn: () => getBroadcastHistory(),
  });
};

export const useBroadcastClubNews = () => {
  const queryClient = useQueryClient();

  return useMutation<BroadcastResponse, Error, BroadcastRequest>({
    mutationFn: (payload) => broadcastClubNews(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...BROADCAST_QUERY_BASE, "history"] });
    },
  });
};

export const useLinkMembershipByStaff = () => {
  const queryClient = useQueryClient();

  return useMutation<MembershipLinkResponse, Error, MembershipLinkRequest>({
    mutationFn: (payload) => linkMembershipByStaff(payload),
    onSuccess: async () => {
      // The merge moves memberships and the TYBID between accounts, so every
      // account and membership view is now stale.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ACCOUNTS_QUERY_BASE }),
        queryClient.invalidateQueries({ queryKey: ["management", "memberships"] }),
        queryClient.invalidateQueries({ queryKey: ["account", "me"] }),
        queryClient.invalidateQueries({ queryKey: ["management", "membership-links"] }),
      ]);
    },
  });
};

export type { BroadcastResponse, MembershipLinkResponse };
