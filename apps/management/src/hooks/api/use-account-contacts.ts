import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getAccountContact,
  getAccountContactAudit,
  issueDeskCode,
  type DeskCode,
  updateAccountContact,
  type AccountContactUpdatePayload,
  type AccountContactUpdateResult,
} from "@/api/agents/account-contacts";

const base = (accountId: string) => ["management", "account-contacts", accountId] as const;

export const useAccountContact = (accountId: string) =>
  useQuery({
    queryKey: [...base(accountId), "contact"],
    queryFn: () => getAccountContact(accountId),
    enabled: Boolean(accountId),
  });

export const useAccountContactAudit = (accountId: string) =>
  useQuery({
    queryKey: [...base(accountId), "audit"],
    queryFn: () => getAccountContactAudit(accountId),
    enabled: Boolean(accountId),
  });

export const useUpdateAccountContact = (accountId: string) => {
  const queryClient = useQueryClient();
  return useMutation<AccountContactUpdateResult, Error, AccountContactUpdatePayload>({
    mutationFn: (payload) => updateAccountContact(accountId, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: base(accountId) }),
        // Email / verified flag show on the account profile too.
        queryClient.invalidateQueries({ queryKey: ["management", "accounts"] }),
      ]);
    },
  });
};

export const useIssueDeskCode = (accountId: string) => {
  const queryClient = useQueryClient();
  return useMutation<DeskCode, Error, void>({
    mutationFn: () => issueDeskCode(accountId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: base(accountId) }),
  });
};
