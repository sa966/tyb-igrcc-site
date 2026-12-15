import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createManualPayment,
  createPaymentAccount,
  createPaymentSplitRule,
  createPaymentType,
  deletePaymentAccount,
  deletePaymentSplitRule,
  getPaymentAccount,
  getPaymentAccountSummary,
  getPaymentAccounts,
  getPaymentAllocations,
  getPaymentBanks,
  getPaymentSplitRules,
  getPaymentStatus,
  getPaymentTypes,
  getPayments,
  syncPaymentAccountWithPaystack,
  type PaymentsListResult,
  verifyPayment,
} from "@/api/agents/payment";
import type {
  CreateManualPaymentRequest,
  CreatePaymentAccountRequest,
  CreatePaymentSplitRuleRequest,
  CreatePaymentTypeRequest,
  GetPaymentSplitRulesParams,
  GetPaymentStatusResponse,
  GetPaymentsParams,
  PaymentAccount,
  PaymentAccountSummary,
  PaymentAllocation,
  PaymentBank,
  PaymentSplitRule,
  PaymentType,
} from "@/api/schemas/payment.schema";

const PAYMENTS_QUERY_BASE = ["management", "payments"] as const;

export const usePayments = (params?: GetPaymentsParams) => {
  const serialized = params ? JSON.stringify(params) : "all";

  return useQuery({
    queryKey: [...PAYMENTS_QUERY_BASE, serialized],
    queryFn: () => getPayments(params),
    select: (result: PaymentsListResult) => result,
  });
};

export const usePaymentStatus = (reference?: string) =>
  useQuery({
    queryKey: [...PAYMENTS_QUERY_BASE, "status", reference],
    queryFn: () => getPaymentStatus(reference ?? ""),
    enabled: Boolean(reference),
    select: (response: GetPaymentStatusResponse) => response.data ?? null,
  });

export const useVerifyPayment = (reference: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => verifyPayment(reference),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: PAYMENTS_QUERY_BASE }),
        queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "status", reference] }),
      ]);
    },
  });
};

export const usePaymentAllocations = (paymentId?: string) =>
  useQuery<PaymentAllocation[]>({
    queryKey: [...PAYMENTS_QUERY_BASE, "allocations", paymentId ?? "none"],
    queryFn: () => getPaymentAllocations(paymentId ?? ""),
    enabled: Boolean(paymentId),
  });

export const usePaymentTypes = () =>
  useQuery<PaymentType[]>({
    queryKey: [...PAYMENTS_QUERY_BASE, "types"],
    queryFn: () => getPaymentTypes(),
  });

export const useCreatePaymentType = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreatePaymentTypeRequest) => createPaymentType(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "types"] });
    },
  });
};

export const usePaymentBanks = (search?: string) => {
  const key = search ? `banks-${search}` : "banks";
  return useQuery<PaymentBank[]>({
    queryKey: [...PAYMENTS_QUERY_BASE, key],
    queryFn: () => getPaymentBanks(search),
  });
};

export const usePaymentAccounts = () =>
  useQuery<PaymentAccount[]>({
    queryKey: [...PAYMENTS_QUERY_BASE, "accounts"],
    queryFn: () => getPaymentAccounts(),
  });

export const useCreatePaymentAccount = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreatePaymentAccountRequest) => createPaymentAccount(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "accounts"] });
    },
  });
};

export const useDeletePaymentAccount = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      accountId,
      force,
    }: {
      accountId: string;
      force?: boolean;
    }) => deletePaymentAccount(accountId, force ?? false),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "accounts"] }),
        queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "account", variables.accountId] }),
        queryClient.invalidateQueries({
          queryKey: [...PAYMENTS_QUERY_BASE, "account", variables.accountId, "summary"],
        }),
        queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "split-rules"] }),
      ]);
    },
  });
};

export const usePaymentAccount = (accountId?: string) =>
  useQuery<PaymentAccount>({
    queryKey: [...PAYMENTS_QUERY_BASE, "account", accountId ?? "none"],
    queryFn: () => getPaymentAccount(accountId ?? ""),
    enabled: Boolean(accountId),
  });

export const usePaymentAccountSummary = (accountId?: string) =>
  useQuery<PaymentAccountSummary | null>({
    queryKey: [...PAYMENTS_QUERY_BASE, "account", accountId ?? "none", "summary"],
    queryFn: async () => {
      const response = await getPaymentAccountSummary(accountId ?? "");
      return response.data ?? null;
    },
    enabled: Boolean(accountId),
  });

export const useSyncPaymentAccount = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (accountId: string) => syncPaymentAccountWithPaystack(accountId),
    onSuccess: async (_data, accountId) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "account", accountId ?? "none"] }),
        queryClient.invalidateQueries({
          queryKey: [...PAYMENTS_QUERY_BASE, "account", accountId ?? "none", "summary"],
        }),
      ]);
    },
  });
};

export const usePaymentSplitRules = (params?: GetPaymentSplitRulesParams) => {
  const serialized = params ? JSON.stringify(params) : "all";
  return useQuery<PaymentSplitRule[]>({
    queryKey: [...PAYMENTS_QUERY_BASE, "split-rules", serialized],
    queryFn: () => getPaymentSplitRules(params),
  });
};

export const useCreatePaymentSplitRule = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreatePaymentSplitRuleRequest) => createPaymentSplitRule(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "split-rules"] });
    },
  });
};

export const useDeletePaymentSplitRule = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (ruleId: string) => deletePaymentSplitRule(ruleId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...PAYMENTS_QUERY_BASE, "split-rules"] });
    },
  });
};

export const useCreateManualPayment = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateManualPaymentRequest) => createManualPayment(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: PAYMENTS_QUERY_BASE });
    },
  });
};
