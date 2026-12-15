import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  creditWallet,
  debitWallet,
  getAdminWalletBalance,
  getAdminWalletTransactions,
  getWalletAccounts,
  getWalletSummary,
} from "@/api/agents/wallet";
import type {
  WalletAccountsParams,
  WalletBalance,
  WalletCreditData,
  WalletCreditRequest,
  WalletDebitData,
  WalletDebitRequest,
} from "@/api/schemas/wallet.schema";

const WALLET_QUERY_BASE = ["management", "wallet"] as const;

export const useAdminWalletBalance = (accountId?: string) =>
  useQuery<WalletBalance>({
    queryKey: [...WALLET_QUERY_BASE, "balance", accountId ?? "none"],
    queryFn: () => getAdminWalletBalance(accountId ?? ""),
    enabled: Boolean(accountId),
  });

export const useAdminWalletTransactions = (accountId?: string, params?: { page?: number; pageSize?: number; movement?: string }) =>
  useQuery({
    queryKey: [...WALLET_QUERY_BASE, "transactions", accountId ?? "none", params],
    queryFn: () => getAdminWalletTransactions(accountId ?? "", params),
    enabled: Boolean(accountId),
  });

export const useWalletSummary = () =>
  useQuery({
    queryKey: [...WALLET_QUERY_BASE, "summary"],
    queryFn: getWalletSummary,
    staleTime: 30_000,
  });

export const useWalletAccounts = (params: WalletAccountsParams) =>
  useQuery({
    queryKey: [...WALLET_QUERY_BASE, "accounts", params],
    queryFn: () => getWalletAccounts(params),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });

// A credit/debit changes the club-wide figures too.
const invalidateOverview = (queryClient: ReturnType<typeof useQueryClient>) =>
  Promise.all([
    queryClient.invalidateQueries({ queryKey: [...WALLET_QUERY_BASE, "summary"] }),
    queryClient.invalidateQueries({ queryKey: [...WALLET_QUERY_BASE, "accounts"] }),
  ]);

export const useCreditWallet = () => {
  const queryClient = useQueryClient();

  return useMutation<WalletCreditData, Error, WalletCreditRequest>({
    mutationFn: (payload: WalletCreditRequest) => creditWallet(payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...WALLET_QUERY_BASE, "balance", variables.accountId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...WALLET_QUERY_BASE, "transactions", variables.accountId],
        }),
        invalidateOverview(queryClient),
      ]);
    },
  });
};

export const useDebitWallet = () => {
  const queryClient = useQueryClient();

  return useMutation<WalletDebitData, Error, WalletDebitRequest>({
    mutationFn: (payload: WalletDebitRequest) => debitWallet(payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...WALLET_QUERY_BASE, "balance", variables.accountId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...WALLET_QUERY_BASE, "transactions", variables.accountId],
        }),
        invalidateOverview(queryClient),
      ]);
    },
  });
};