import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getAccountPayments } from "@/api/agents/payment";
import { setRepositoryLock } from "@/api/agents/membership";
import {
  createAccount,
  deleteAccount,
  getAccountBookings,
  getAccountMemberships,
  getAccountProfile,
  getAccountRounds,
  getAccountStats,
  getAccounts,
  type AccountsListResult,
  updateAccount,
} from "@/api/agents/accounts";
import type {
  Account,
  CreateAccountRequest,
  GetAccountBookingsResponse,
  GetAccountMembershipsResponse,
  GetAccountProfileResponse,
  GetAccountRoundsResponse,
  GetAccountStatsResponse,
  GetAccountsParams,
  UpdateAccountRequest,
} from "@/api/schemas/accounts.schema";

const ACCOUNTS_QUERY_BASE = ['management', 'accounts'] as const;

type UseAccountsOptions = {
  enabled?: boolean;
  staleTime?: number;
  refetchInterval?: number | false;
};

type UseAccountsResult = {
  items: Account[];
  total: number;
  page: number;
  pageSize: number;
  raw: AccountsListResult['raw'] | undefined;
};

export const useAccounts = (params?: GetAccountsParams, options?: UseAccountsOptions) => {
  const serialized = params ? JSON.stringify(params) : 'all';

  return useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, serialized],
    queryFn: () => getAccounts(params),
    enabled: options?.enabled ?? true,
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
    select: (result): UseAccountsResult => ({
      items: result.items,
      total: result.total,
      page: result.page,
      pageSize: result.pageSize,
      raw: result.raw,
    }),
  });
};

export const useAccountProfile = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'profile', accountId ?? 'self'],
    queryFn: () => getAccountProfile(accountId),
    enabled: Boolean(accountId),
    select: (response: GetAccountProfileResponse) => response.data ?? null,
  });

export const useAccountStats = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'stats', accountId],
    queryFn: () => getAccountStats(accountId ?? ''),
    enabled: Boolean(accountId),
    select: (response: GetAccountStatsResponse) => response.data ?? null,
  });

export const useAccountRounds = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'rounds', accountId],
    queryFn: () => getAccountRounds(accountId ?? ''),
    enabled: Boolean(accountId),
    select: (response: GetAccountRoundsResponse) => response.data ?? response.rounds ?? [],
  });

export const useAccountPayments = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'payments', accountId],
    queryFn: () => getAccountPayments(accountId ?? ''),
    enabled: Boolean(accountId),
  });

export const useAccountBookings = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'bookings', accountId],
    queryFn: () => getAccountBookings(accountId ?? ''),
    enabled: Boolean(accountId),
    select: (response: GetAccountBookingsResponse) => response.data ?? response.bookings ?? [],
  });

export const useAccountMemberships = (accountId?: string) =>
  useQuery({
    queryKey: [...ACCOUNTS_QUERY_BASE, 'memberships', accountId],
    queryFn: () => getAccountMemberships(accountId ?? ''),
    enabled: Boolean(accountId),
    select: (response: GetAccountMembershipsResponse) => response.data ?? response.memberships ?? [],
  });

export const useUpdateAccount = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ accountId, payload }: { accountId: string; payload: UpdateAccountRequest }) =>
      updateAccount(accountId, payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ACCOUNTS_QUERY_BASE }),
        queryClient.invalidateQueries({
          queryKey: [...ACCOUNTS_QUERY_BASE, 'profile', variables.accountId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...ACCOUNTS_QUERY_BASE, 'stats', variables.accountId],
        }),
      ]);
    },
  });
};

export const useCreateAccount = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateAccountRequest) => createAccount(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ACCOUNTS_QUERY_BASE });
    },
  });
};

export const useDeleteAccount = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (accountId: string) => deleteAccount(accountId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ACCOUNTS_QUERY_BASE });
    },
  });
};

export const useSetRepositoryLock = (accountId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (locked: boolean) => setRepositoryLock(accountId, locked),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...ACCOUNTS_QUERY_BASE, 'profile', accountId] }),
  });
};
