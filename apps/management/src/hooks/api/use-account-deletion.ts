import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  cancelAccountDeletion,
  getAccountDeletionStatus,
  getDeletionRequests,
  processDeletionRequest,
  rejectDeletionRequest,
  type AccountDeletionStatus,
  type DeletionRequest,
  type DeletionRequestStatus,
} from "@/api/agents/account-deletion";

const QUERY_BASE = ["management", "account-deletion"] as const;

export const useDeletionRequests = (status?: DeletionRequestStatus) =>
  useQuery({
    queryKey: [...QUERY_BASE, "requests", status ?? "all"],
    queryFn: () => getDeletionRequests(status),
  });

export const useAccountDeletionStatus = (accountId: string) =>
  useQuery({
    queryKey: [...QUERY_BASE, "account", accountId],
    queryFn: () => getAccountDeletionStatus(accountId),
    enabled: Boolean(accountId),
  });

const useInvalidate = () => {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: QUERY_BASE }),
      queryClient.invalidateQueries({ queryKey: ["management", "accounts"] }),
    ]);
};

export const useProcessDeletionRequest = () => {
  const invalidate = useInvalidate();
  return useMutation<DeletionRequest, Error, { id: string; account_id: string; note?: string }>({
    mutationFn: ({ id, ...input }) => processDeletionRequest(id, input),
    onSuccess: async () => {
      await invalidate();
    },
  });
};

export const useRejectDeletionRequest = () => {
  const invalidate = useInvalidate();
  return useMutation<DeletionRequest, Error, { id: string; note: string }>({
    mutationFn: ({ id, note }) => rejectDeletionRequest(id, note),
    onSuccess: async () => {
      await invalidate();
    },
  });
};

export const useCancelAccountDeletion = () => {
  const invalidate = useInvalidate();
  return useMutation<AccountDeletionStatus, Error, string>({
    mutationFn: (accountId) => cancelAccountDeletion(accountId),
    onSuccess: async () => {
      await invalidate();
    },
  });
};
