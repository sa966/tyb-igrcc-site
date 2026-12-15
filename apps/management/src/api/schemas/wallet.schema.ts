import { z } from "zod";

import { toCamelCaseDeep } from "@/lib/case";

export const walletBalanceSchema = z.object({
  balance: z.number().nullable().optional(),
  currency: z.string().nullable().optional(),
});

export type WalletBalance = z.infer<typeof walletBalanceSchema>;

const walletTransactionRawSchema = z.object({
  id: z.string().uuid().nullable().optional(),
  account_id: z.string().nullable().optional(),
  accountId: z.string().nullable().optional(),
  type: z.string().nullable().optional(),
  movement: z.string().nullable().optional(),
  amount: z.number().nullable().optional(),
  balance_after: z.number().nullable().optional(),
  balanceAfter: z.number().nullable().optional(),
  payment_id: z.string().nullable().optional(),
  paymentId: z.string().nullable().optional(),
  notes: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
  createdAt: z.string().nullable().optional(),
});

export const walletTransactionSchema = walletTransactionRawSchema.transform((data) => ({
  id: data.id ?? null,
  accountId: data.accountId ?? data.account_id ?? null,
  type: data.type ?? null,
  movement: data.movement ?? null,
  amount: data.amount ?? null,
  balanceAfter: data.balanceAfter ?? data.balance_after ?? null,
  paymentId: data.paymentId ?? data.payment_id ?? null,
  notes: data.notes ?? null,
  createdAt: data.createdAt ?? data.created_at ?? null,
}));

export type WalletTransaction = z.infer<typeof walletTransactionSchema>;

const paginationMetaSchema = z.object({
  page: z.number().optional(),
  pageSize: z.number().optional(),
  page_size: z.number().optional(),
  total: z.number().optional(),
  totalPages: z.number().optional(),
  total_pages: z.number().optional(),
}).optional();

export const adminWalletTransactionsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.array(walletTransactionRawSchema).optional(),
  meta: paginationMetaSchema,
});

export type AdminWalletTransactionsResponse = z.infer<typeof adminWalletTransactionsResponseSchema>;

export const walletCreditRequestSchema = z.object({
  accountId: z.string().min(1, "Golfer is required"),
  amount: z.number().positive("Amount must be greater than zero"),
  caption: z.string().trim().max(280).optional(),
});

export type WalletCreditRequest = z.infer<typeof walletCreditRequestSchema>;

export const walletCreditResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      balance: z.number().nullable().optional(),
      currency: z.string().nullable().optional(),
      transaction: walletTransactionRawSchema.optional().nullable(),
      payment_id: z.string().nullable().optional(),
      payment_reference: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
});

export type WalletCreditData = NonNullable<z.infer<typeof walletCreditResponseSchema>["data"]>;

export const walletDebitRequestSchema = z.object({
  accountId: z.string().min(1, "Golfer is required"),
  amount: z.number().positive("Amount must be greater than zero"),
  caption: z.string().trim().max(280).optional(),
});

export type WalletDebitRequest = z.infer<typeof walletDebitRequestSchema>;

export const walletDebitResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      balance: z.number().nullable().optional(),
      currency: z.string().nullable().optional(),
      transaction: walletTransactionRawSchema.optional().nullable(),
    })
    .nullable()
    .optional(),
});

export type WalletDebitData = NonNullable<z.infer<typeof walletDebitResponseSchema>["data"]>;

// --- Club-wide overview (admin Wallet page). Wire is snake_case; parsed
// after toCamelCaseDeep, every field tolerant of absence/strings.

const optionalString = z.string().nullable().optional().transform((v) => v ?? null);
const money = z
  .union([z.number(), z.string()])
  .nullable()
  .optional()
  .transform((v) => {
    const n = v == null || v === "" ? 0 : Number(v);
    return Number.isFinite(n) ? n : 0;
  });

const topupSplitSchema = z
  .object({ paystack: money, manual: money, total: money })
  .nullable()
  .optional()
  .transform((v) => v ?? { paystack: 0, manual: 0, total: 0 });

const walletHolderObject = z.object({
  accountId: z.string(),
  name: optionalString,
  email: optionalString,
  phone: optionalString,
  tybid: optionalString,
  membershipNumber: optionalString,
  balance: money,
});

export const walletHolderSchema = z.preprocess(toCamelCaseDeep, walletHolderObject);
export type WalletHolder = z.infer<typeof walletHolderObject>;

const walletSummaryObject = z.object({
  totalBalance: money,
  fundedWallets: money,
  totalWallets: money,
  averageBalance: money,
  topupsThisMonth: topupSplitSchema,
  topupsAllTime: topupSplitSchema,
  spendThisMonth: money,
  spendAllTime: money,
  topHolders: z.array(walletHolderObject).nullable().optional().transform((v) => v ?? []),
});

export const walletSummarySchema = z.preprocess(toCamelCaseDeep, walletSummaryObject);
export type WalletSummary = z.infer<typeof walletSummaryObject>;

const walletAccountRowObject = walletHolderObject.extend({
  lastActivityAt: optionalString,
  topupsTotal: money,
  spendTotal: money,
});

export const walletAccountRowSchema = z.preprocess(toCamelCaseDeep, walletAccountRowObject);
export type WalletAccountRow = z.infer<typeof walletAccountRowObject>;

export const WALLET_ACCOUNT_SORTS = [
  "balance_desc",
  "balance_asc",
  "name_asc",
  "last_activity_desc",
] as const;
export type WalletAccountSort = (typeof WALLET_ACCOUNT_SORTS)[number];

export type WalletAccountsParams = {
  q?: string;
  sort?: WalletAccountSort;
  fundedOnly?: boolean;
  page?: number;
  pageSize?: number;
};

export const walletAccountsResponseSchema = z.preprocess(
  toCamelCaseDeep,
  z.object({
    data: z.array(walletAccountRowObject).nullable().optional().transform((v) => v ?? []),
    meta: z
      .object({
        page: money,
        pageSize: money,
        total: money,
        totalPages: money,
      })
      .partial()
      .nullable()
      .optional(),
    totals: z
      .object({ balance: money, count: money })
      .nullable()
      .optional()
      .transform((v) => v ?? { balance: 0, count: 0 }),
  }),
);

export type WalletAccountsResult = {
  items: WalletAccountRow[];
  page: number;
  pageSize: number;
  total: number;
  totals: { balance: number; count: number };
};
