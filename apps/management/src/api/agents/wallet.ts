import { apiClient } from "../client";
import {
  adminWalletTransactionsResponseSchema,
  walletBalanceSchema,
  walletCreditRequestSchema,
  walletCreditResponseSchema,
  walletDebitRequestSchema,
  walletDebitResponseSchema,
  walletTransactionSchema,
  walletAccountsResponseSchema,
  walletSummarySchema,
  type WalletAccountsParams,
  type WalletAccountsResult,
  type WalletBalance,
  type WalletSummary,
  type WalletCreditData,
  type WalletCreditRequest,
  type WalletDebitData,
  type WalletDebitRequest,
  type WalletTransaction,
} from "../schemas/wallet.schema";

export const getAdminWalletBalance = async (accountId: string): Promise<WalletBalance> => {
  const response = await apiClient.get(`/payments/wallet/admin/${accountId}/`);
  const parsed = walletBalanceSchema.parse(response.data?.data ?? response.data);
  return parsed;
};

export const getAdminWalletTransactions = async (
  accountId: string,
  params?: { page?: number; pageSize?: number; movement?: string },
): Promise<{ items: WalletTransaction[]; total: number }> => {
  const query = new URLSearchParams();
  query.set("page", String(params?.page ?? 1));
  query.set("page_size", String(params?.pageSize ?? 20));
  if (params?.movement) query.set("movement", params.movement);
  const response = await apiClient.get(
    `/payments/wallet/admin/${accountId}/transactions/?${query.toString()}`,
  );
  const parsed = adminWalletTransactionsResponseSchema.parse(response.data);
  const items = parsed.data ?? [];
  return { items: items.map((item) => walletTransactionSchema.parse(item)), total: parsed.meta?.total ?? items.length };
};

export const creditWallet = async (payload: WalletCreditRequest): Promise<WalletCreditData> => {
  const body = walletCreditRequestSchema.parse(payload);
  const response = await apiClient.post("/payments/wallet/admin/credit/", {
    account_id: body.accountId,
    amount: body.amount,
    caption: body.caption,
  });
  const parsed = walletCreditResponseSchema.parse(response.data);
  if (!parsed.data) {
    throw new Error("Wallet was credited but the response contained no data");
  }
  return parsed.data;
};

export const debitWallet = async (payload: WalletDebitRequest): Promise<WalletDebitData> => {
  const body = walletDebitRequestSchema.parse(payload);
  const response = await apiClient.post("/payments/wallet/admin/debit/", {
    account_id: body.accountId,
    amount: body.amount,
    caption: body.caption,
  });
  const parsed = walletDebitResponseSchema.parse(response.data);
  if (!parsed.data) {
    throw new Error("Wallet was debited but the response contained no data");
  }
  return parsed.data;
};

export const getWalletSummary = async (): Promise<WalletSummary> => {
  const response = await apiClient.get("/payments/wallet/admin/summary/");
  return walletSummarySchema.parse(response.data?.data ?? {});
};

export const getWalletAccounts = async (
  params: WalletAccountsParams,
): Promise<WalletAccountsResult> => {
  const response = await apiClient.get("/payments/wallet/admin/accounts/", {
    params: {
      q: params.q || undefined,
      sort: params.sort ?? "balance_desc",
      funded_only: params.fundedOnly ? "true" : "false",
      page: params.page ?? 1,
      page_size: params.pageSize ?? 20,
    },
  });
  const parsed = walletAccountsResponseSchema.parse(response.data ?? {});
  return {
    items: parsed.data,
    page: parsed.meta?.page || params.page || 1,
    pageSize: parsed.meta?.pageSize || params.pageSize || 20,
    total: parsed.meta?.total ?? parsed.totals.count,
    totals: parsed.totals,
  };
};
