import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  dismissLinkCandidate,
  getLinkCandidates,
  getMembershipRecord,
  getPendingSyncRequests,
  reviewSyncRequest,
} from "@/api/agents/membership-links";

export const MEMBERSHIP_LINKS_QUERY_BASE = ["management", "membership-links"] as const;

export const useMembershipRecord = (tybid: string) =>
  useQuery({
    queryKey: [...MEMBERSHIP_LINKS_QUERY_BASE, "record", tybid],
    queryFn: () => getMembershipRecord(tybid),
    enabled: tybid.length >= 2,
    retry: false,
  });

export const useLinkCandidates = (accountId?: string) =>
  useQuery({
    queryKey: [...MEMBERSHIP_LINKS_QUERY_BASE, "candidates", accountId ?? "all"],
    queryFn: () => getLinkCandidates(accountId),
  });

export const usePendingSyncRequests = () =>
  useQuery({
    queryKey: [...MEMBERSHIP_LINKS_QUERY_BASE, "requests"],
    queryFn: getPendingSyncRequests,
  });

export const useDismissLinkCandidate = () => {
  const queryClient = useQueryClient();
  return useMutation<void, Error, { accountId: string; tybid: string }>({
    mutationFn: ({ accountId, tybid }) => dismissLinkCandidate(accountId, tybid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: MEMBERSHIP_LINKS_QUERY_BASE }),
  });
};

export const useReviewSyncRequest = () => {
  const queryClient = useQueryClient();
  return useMutation<void, Error, { id: string; approve: boolean }>({
    mutationFn: ({ id, approve }) => reviewSyncRequest(id, approve ? "approve" : "reject"),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: MEMBERSHIP_LINKS_QUERY_BASE }),
        queryClient.invalidateQueries({ queryKey: ["management", "accounts"] }),
        queryClient.invalidateQueries({ queryKey: ["management", "memberships"] }),
      ]).then(() => undefined),
  });
};
