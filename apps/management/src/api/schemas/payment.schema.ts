import { z } from 'zod';

import { toCamelCaseDeep } from '@/lib/case';

const metadataSchema = z
  .union([z.string(), z.record(z.string(), z.any())])
  .optional()
  .nullable();

const gatewayResponseSchema = z
  .union([z.string(), z.record(z.string(), z.any())])
  .optional()
  .nullable();

const paginationMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    page_size: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
    total_pages: z.number().optional(),
  })
  .optional();

const paymentTypeInfoSchema = z
  .object({
    id: z.string().optional().nullable(),
    name: z.string().optional().nullable(),
    code: z.string().optional().nullable(),
    description: z.string().optional().nullable(),
    isActive: z.boolean().optional().nullable(),
    is_active: z.boolean().optional().nullable(),
  })
  .optional()
  .nullable();

const actorProfileSchema = z
  .preprocess(toCamelCaseDeep, z.object({
    id: z.string().optional().nullable(),
    email: z.string().optional().nullable(),
    username: z.string().optional().nullable(),
    firstName: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    profileImageUrl: z.string().optional().nullable(),
    profile_image_url: z.string().optional().nullable(),
    accountType: z.string().optional().nullable(),
    account_type: z.string().optional().nullable(),
  }).nullable())
  .optional();

const paymentRawSchema = z.object({
  id: z.string().uuid(),
  reference: z.string().optional().nullable(),
  gatewayId: z.string().optional().nullable(),
  gateway_id: z.string().optional().nullable(),
  gateway: z
    .object({
      id: z.string().optional().nullable(),
      name: z.string().optional().nullable(),
      description: z.string().optional().nullable(),
      isActive: z.boolean().optional().nullable(),
      is_active: z.boolean().optional().nullable(),
    })
    .optional()
    .nullable(),
  amount: z.number().optional().nullable(),
  currency: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  payment_method: z.string().optional().nullable(),
  method: z.string().optional().nullable(),
  paymentTypeId: z.string().optional().nullable(),
  payment_type_id: z.string().optional().nullable(),
  paymentType: paymentTypeInfoSchema,
  payment_type: paymentTypeInfoSchema,
  paymentTypeName: z.string().optional().nullable(),
  payment_type_name: z.string().optional().nullable(),
  paymentTypeCode: z.string().optional().nullable(),
  payment_type_code: z.string().optional().nullable(),
  payer_name: z.string().optional().nullable(),
  payerName: z.string().optional().nullable(),
  accountId: z.string().optional().nullable(),
  account_id: z.string().optional().nullable(),
  entityId: z.string().optional().nullable(),
  entity_id: z.string().optional().nullable(),
  entityType: z.string().optional().nullable(),
  entity_type: z.string().optional().nullable(),
  isManual: z.boolean().optional().nullable(),
  is_manual: z.boolean().optional().nullable(),
  gatewayTransactionId: z.string().optional().nullable(),
  gateway_transaction_id: z.string().optional().nullable(),
  gatewayResponse: gatewayResponseSchema,
  gateway_response: gatewayResponseSchema,
  authorizationUrl: z.string().optional().nullable(),
  authorization_url: z.string().optional().nullable(),
  accessCode: z.string().optional().nullable(),
  access_code: z.string().optional().nullable(),
  paidAt: z.string().optional().nullable(),
  paid_at: z.string().optional().nullable(),
  metadata: metadataSchema,
  metadata_json: metadataSchema,
  notes: z.string().optional().nullable(),
  createdBy: z.string().optional().nullable(),
  created_by: z.string().optional().nullable(),
  createdByAccount: actorProfileSchema,
  created_by_account: actorProfileSchema,
  createdAt: z.string().optional().nullable(),
  created_at: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  updated_at: z.string().optional().nullable(),
});

const parseJsonSafe = (value: unknown) => {
  if (typeof value !== 'string') return value ?? undefined;
  try {
    const parsed = JSON.parse(value);
    return parsed ?? undefined;
  } catch {
    return undefined;
  }
};

const toLowerStatus = (status?: string | null) =>
  typeof status === 'string' ? status.toLowerCase() : undefined;

// Payment Schema (normalized)
export const paymentSchema = paymentRawSchema.transform((data) => {
  const metadataRaw = data.metadata ?? data.metadata_json;
  const metadataParsed = parseJsonSafe(metadataRaw);
  const metadata =
    metadataParsed && typeof metadataParsed === 'object' ? (metadataParsed as Record<string, unknown>) : undefined;

  const gatewayResponseRaw = data.gatewayResponse ?? data.gateway_response;
  const gatewayResponseParsed = parseJsonSafe(gatewayResponseRaw);

  const accountIdFromMetadata =
    (metadata?.account_id as string | undefined) ??
    (metadata?.accountId as string | undefined) ??
    undefined;

  const entityIdFromMetadata =
    (metadata?.entity_id as string | undefined) ??
    (metadata?.entityId as string | undefined) ??
    (metadata?.tee_time_id as string | undefined) ??
    undefined;

  const entityTypeFromMetadata =
    (metadata?.entity_type as string | undefined) ??
    (metadata?.entityType as string | undefined) ??
    (metadata?.booking_type as string | undefined) ??
    undefined;

  const playersCount =
    typeof metadata?.players_count === 'number'
      ? metadata.players_count
      : typeof metadata?.players_count === 'string'
      ? Number.parseInt(metadata.players_count, 10)
      : undefined;

  const normalizedStatus = toLowerStatus(data.status);
  const gatewayInfo = data.gateway ?? undefined;
  const dataRecord = data as Record<string, unknown>;
  const paymentTypeId = data.paymentTypeId ?? data.payment_type_id ?? null;
  const paymentTypeName = data.paymentTypeName ?? data.payment_type_name ?? null;
  const paymentTypeCode = data.paymentTypeCode ?? data.payment_type_code ?? null;
  const paymentTypeInfo = data.paymentType ?? data.payment_type ?? (
    paymentTypeName || paymentTypeCode
      ? { id: paymentTypeId, name: paymentTypeName, code: paymentTypeCode }
      : undefined
  );
  const createdByAccountInfo = data.createdByAccount ?? (dataRecord.created_by_account as typeof data.createdByAccount | undefined) ?? undefined;
  const manualFlag =
    typeof data.isManual === 'boolean'
      ? data.isManual
      : typeof dataRecord.is_manual === 'boolean'
      ? dataRecord.is_manual as boolean
      : undefined;

  return {
    id: data.id,
    reference: data.reference ?? null,
    gatewayId: data.gatewayId ?? data.gateway_id ?? null,
    gateway: gatewayInfo
      ? {
          name:
            typeof gatewayInfo.name === 'string'
              ? gatewayInfo.name
              : typeof gatewayInfo.description === 'string'
              ? gatewayInfo.description
              : undefined,
          description:
            typeof gatewayInfo.description === 'string' ? gatewayInfo.description : undefined,
          isActive: gatewayInfo.isActive ?? gatewayInfo.is_active ?? undefined,
        }
      : undefined,
    amount: data.amount ?? null,
    currency: data.currency ?? null,
    status: normalizedStatus ?? 'pending',
    method: data.method ?? data.payment_method ?? null,
    paymentTypeId,
    paymentType: paymentTypeInfo
      ? {
          id: paymentTypeInfo.id ?? null,
          name: paymentTypeInfo.name ?? null,
          code: paymentTypeInfo.code ?? null,
          description: paymentTypeInfo.description ?? null,
          isActive: paymentTypeInfo.isActive ?? paymentTypeInfo.is_active ?? undefined,
        }
      : undefined,
    accountId: data.accountId ?? data.account_id ?? accountIdFromMetadata ?? null,
    payerName: data.payerName ?? data.payer_name ?? null,
    entityId: data.entityId ?? data.entity_id ?? entityIdFromMetadata ?? null,
    entityType: data.entityType ?? data.entity_type ?? entityTypeFromMetadata ?? null,
    isManual: typeof manualFlag === 'boolean' ? manualFlag : false,
    gatewayTransactionId: data.gatewayTransactionId ?? data.gateway_transaction_id ?? null,
    gatewayResponse: gatewayResponseParsed,
    gatewayResponseRaw:
      typeof gatewayResponseRaw === 'string'
        ? gatewayResponseRaw
        : gatewayResponseParsed
        ? JSON.stringify(gatewayResponseParsed)
        : null,
    authorizationUrl: data.authorizationUrl ?? data.authorization_url ?? null,
    accessCode: data.accessCode ?? data.access_code ?? null,
    paidAt: data.paidAt ?? data.paid_at ?? null,
    metadata,
    notes: data.notes ?? null,
    metadataRaw:
      typeof metadataRaw === 'string'
        ? metadataRaw
        : metadata
        ? JSON.stringify(metadata)
        : null,
    playersCount: Number.isFinite(playersCount) ? (playersCount as number) : null,
    createdBy: data.createdBy ?? data.created_by ?? null,
    createdByAccount: createdByAccountInfo
      ? {
          id: createdByAccountInfo.id ?? null,
          email: createdByAccountInfo.email ?? null,
          username: createdByAccountInfo.username ?? null,
          firstName: createdByAccountInfo.firstName ?? null,
          lastName: createdByAccountInfo.lastName ?? null,
          profileImageUrl:
            createdByAccountInfo.profileImageUrl ?? createdByAccountInfo.profile_image_url ?? null,
          accountType: createdByAccountInfo.accountType ?? createdByAccountInfo.account_type ?? null,
        }
      : undefined,
    createdAt: data.createdAt ?? data.created_at ?? null,
    updatedAt: data.updatedAt ?? data.updated_at ?? null,
  };
});

// Verify Payment Response
export const verifyPaymentResponseSchema = z.object({
  data: paymentSchema.optional(),
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Get Payment Status Response
export const getPaymentStatusResponseSchema = z.object({
  data: z
    .object({
      status: z.enum(['pending', 'processing', 'success', 'failed', 'cancelled', 'refunded']).optional(),
      reference: z.string().optional(),
      amount: z.number().optional(),
      currency: z.string().optional(),
    })
    .optional(),
});

// Get Payments Query Params
export const getPaymentsParamsSchema = z.object({
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
  status: z.enum(['pending', 'processing', 'pending_or_processing', 'completed', 'success', 'paid', 'failed', 'cancelled', 'refunded']).optional(),
  accountId: z.string().uuid().optional(),
  search: z.string().optional(),
  /** Club days, YYYY-MM-DD. */
  start: z.string().optional(),
  end: z.string().optional(),
  /** Payment type code. */
  type: z.string().optional(),
  channel: z.enum(['paystack', 'manual', 'wallet', 'wallet_credit']).optional(),
});

// Get Payments Response
export const getPaymentsResponseSchema = z.object({
  data: z.array(paymentSchema).optional(),
  payments: z.array(paymentSchema).optional(),
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
  meta: paginationMetaSchema,
});

// Payment type schema
export const paymentTypeSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  code: z.string(),
  description: z.string().optional().nullable(),
  isActive: z.boolean().optional(),
  is_active: z.boolean().optional(),
  createdAt: z.string().optional().nullable(),
  created_at: z.string().optional().nullable(),
});

export const normalizedPaymentTypeSchema = paymentTypeSchema.transform((type) => ({
  id: type.id,
  name: type.name,
  code: type.code,
  description: type.description ?? null,
  isActive: type.isActive ?? type.is_active ?? true,
  createdAt: type.createdAt ?? type.created_at ?? null,
}));

export const bankSchema = z.object({
  name: z.string(),
  code: z.string(),
  country: z.string().optional(),
});

// Snake_case on the wire (raw DB rows); converted before parsing.
export const paymentAccountSchema = z.preprocess(toCamelCaseDeep, z.object({
  id: z.string().uuid(),
  accountName: z.string(),
  accountNumber: z.string(),
  accountHolderName: z.string().optional().nullable(),
  bankName: z.string().optional().nullable(),
  bankCode: z.string().optional().nullable(),
  description: z.string().optional().nullable(),
  isActive: z.boolean().optional(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
}));

export const paymentAccountSummarySchema = z.preprocess(toCamelCaseDeep, z.object({
  accountId: z.string().uuid(),
  balance: z.number().optional(),
  totalInflow: z.number().optional(),
  totalOutflow: z.number().optional(),
  lastSyncAt: z.string().optional().nullable(),
}));

export const paymentAllocationSchema = z.object({
  id: z.string().uuid(),
  paymentId: z.string().uuid().optional(),
  payment_id: z.string().uuid().optional(),
  paymentAccountId: z.string().uuid().optional(),
  payment_account_id: z.string().uuid().optional(),
  paymentAccountName: z.string().optional().nullable(),
  payment_account_name: z.string().optional().nullable(),
  paymentAccountNumber: z.string().optional().nullable(),
  payment_account_number: z.string().optional().nullable(),
  splitPercentage: z.number().optional(),
  split_percentage: z.number().optional(),
  amount: z.number().optional(),
  allocatedAmount: z.number().optional(),
  allocated_amount: z.number().optional(),
  isPrimary: z.boolean().optional(),
  is_primary: z.boolean().optional(),
});

export const paymentSplitRuleSchema = z.object({
  id: z.string().uuid(),
  paymentTypeId: z.string().uuid().optional(),
  paystackSplitCode: z.string().optional().nullable(),
  allocations: z.array(paymentAllocationSchema).optional(),
  isActive: z.boolean().optional(),
});

export const paymentStatementSchema = z.preprocess(toCamelCaseDeep, z.object({
  id: z.string().uuid(),
  accountId: z.string().uuid(),
  amount: z.number(),
  currency: z.string().optional(),
  description: z.string().optional().nullable(),
  occurredAt: z.string().optional(),
}));

export const createPaymentTypeRequestSchema = z.object({
  name: z.string().min(1),
  code: z.string().min(1),
  description: z.string().optional(),
  isActive: z.boolean().optional(),
});

export const createPaymentAccountRequestSchema = z.object({
  accountName: z.string().min(1),
  description: z.string().optional(),
  accountNumber: z.string().min(1),
  bankName: z.string().optional(),
  bankCode: z.string().optional(),
  accountHolderName: z.string().optional(),
  isActive: z.boolean().optional(),
});

export const updatePaymentAccountRequestSchema = z.object({
  accountName: z.string().min(1).optional(),
  description: z.string().optional(),
  accountNumber: z.string().min(1).optional(),
  bankName: z.string().optional(),
  bankCode: z.string().optional(),
  accountHolderName: z.string().optional(),
  isActive: z.boolean().optional(),
});

export const paymentSplitAllocationSchema = z.object({
  payment_account_id: z.string().uuid(),
  split_percentage: z.number(),
  is_primary: z.boolean().optional(),
});

export const createPaymentSplitRuleRequestSchema = z.object({
  payment_type_id: z.string().uuid(),
  allocations: z.array(paymentSplitAllocationSchema).min(1),
});

export const updatePaymentSplitRuleRequestSchema = z.object({
  split_percentage: z.number().positive().optional(),
  is_primary: z.boolean().optional(),
  is_active: z.boolean().optional(),
});

export const createPaymentSplitRuleResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z
    .union([
      paymentSplitRuleSchema,
      z.object({
        success: z.boolean().optional(),
        message: z.string().optional(),
      }),
      z.record(z.string(), z.any()),
    ])
    .optional()
    .nullable(),
});

export const createManualPaymentRequestSchema = z.object({
  amount: z.number().positive(),
  paymentTypeId: z.string().uuid(),
  currency: z.string().optional(),
  method: z.string().optional(),
  notes: z.string().optional(),
  metadata: z.record(z.string(), z.any()).optional(),
});

export const manualPaymentResponseSchema = z.object({
  data: z.union([paymentSchema, paymentRawSchema, z.record(z.string(), z.any())]).optional().nullable(),
  status_code: z.number().optional(),
  message: z.string().optional(),
});

export const getPaymentAllocationsResponseSchema = z.object({
  data: z.array(paymentAllocationSchema).optional(),
  allocations: z.array(paymentAllocationSchema).optional(),
});

export const getPaymentTypesResponseSchema = z.object({
  data: z.array(normalizedPaymentTypeSchema).optional(),
  payment_types: z.array(normalizedPaymentTypeSchema).optional(),
});

export const getBanksResponseSchema = z.object({
  data: z.array(bankSchema).optional(),
  banks: z.array(bankSchema).optional(),
});

export const getPaymentAccountsResponseSchema = z.object({
  data: z.array(paymentAccountSchema).optional(),
  accounts: z.array(paymentAccountSchema).optional(),
});

export const getPaymentAccountResponseSchema = z.object({
  data: paymentAccountSchema.optional(),
  account: paymentAccountSchema.optional(),
});

export const getPaymentAccountSummaryResponseSchema = z.object({
  data: paymentAccountSummarySchema.optional(),
});

export const getPaymentStatementsParamsSchema = z.object({
  periodType: z.enum(["daily", "weekly", "monthly", "quarterly", "yearly"]).optional(),
  startDate: z.string().optional(),
  endDate: z.string().optional(),
  accountId: z.string().uuid().optional(),
  paymentTypeId: z.string().uuid().optional(),
});

export const getPaymentStatementsResponseSchema = z.object({
  // The endpoint returns a paginated envelope: {data: {data: [...], meta}}.
  data: z
    .preprocess(
      (value) =>
        value && !Array.isArray(value) && typeof value === 'object'
          ? (value as { data?: unknown }).data
          : value,
      z.array(paymentStatementSchema),
    )
    .optional(),
  statements: z.array(paymentStatementSchema).optional(),
});

export const getPaymentSplitRulesResponseSchema = z.object({
  data: z.array(paymentSplitRuleSchema).optional(),
  split_rules: z.array(paymentSplitRuleSchema).optional(),
});

export const getPaymentSplitRulesParamsSchema = z.object({
  paymentTypeId: z.string().uuid().optional(),
  isActive: z.boolean().optional(),
  groupBy: z.enum(["split_code", "payment_type"]).optional(),
});

export const basicPaymentMessageSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z.any().optional(),
});

export const setGreenFeeOverrideRequestSchema = z.object({
  amount: z.number().positive(),
});

export const greenFeeOverrideResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      accountId: z.string().optional(),
      amount: z.number().optional(),
      updatedAt: z.string().optional(),
    })
    .passthrough()
    .optional()
    .nullable(),
});

export const setTeeTimeOverrideRequestSchema = z.object({
  amount: z.number().positive(),
});

export const teeTimeOverrideResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      accountId: z.string().optional(),
      amount: z.number().optional(),
      updatedAt: z.string().optional(),
    })
    .passthrough()
    .optional()
    .nullable(),
});

// Export types
export type Payment = z.infer<typeof paymentSchema>;
export type VerifyPaymentResponse = z.infer<typeof verifyPaymentResponseSchema>;
export type GetPaymentStatusResponse = z.infer<typeof getPaymentStatusResponseSchema>;
export type GetPaymentsParams = z.infer<typeof getPaymentsParamsSchema>;
export type GetPaymentsResponse = z.infer<typeof getPaymentsResponseSchema>;
export type PaymentType = z.infer<typeof normalizedPaymentTypeSchema>;
export type PaymentAccount = z.infer<typeof paymentAccountSchema>;
export type PaymentAllocation = z.infer<typeof paymentAllocationSchema>;
export type PaymentSplitRule = z.infer<typeof paymentSplitRuleSchema>;
export type PaymentAccountSummary = z.infer<typeof paymentAccountSummarySchema>;
export type PaymentStatement = z.infer<typeof paymentStatementSchema>;
export type CreatePaymentTypeRequest = z.infer<typeof createPaymentTypeRequestSchema>;
export type CreatePaymentAccountRequest = z.infer<typeof createPaymentAccountRequestSchema>;
export type UpdatePaymentAccountRequest = z.infer<typeof updatePaymentAccountRequestSchema>;
export type CreatePaymentSplitRuleRequest = z.infer<typeof createPaymentSplitRuleRequestSchema>;
export type UpdatePaymentSplitRuleRequest = z.infer<typeof updatePaymentSplitRuleRequestSchema>;
export type CreatePaymentSplitRuleResponse = z.infer<typeof createPaymentSplitRuleResponseSchema>;
export type CreateManualPaymentRequest = z.infer<typeof createManualPaymentRequestSchema>;
export type GetPaymentStatementsParams = z.infer<typeof getPaymentStatementsParamsSchema>;
export type GetPaymentSplitRulesParams = z.infer<typeof getPaymentSplitRulesParamsSchema>;
export type PaymentBank = z.infer<typeof bankSchema>;
export type BasicPaymentMessage = z.infer<typeof basicPaymentMessageSchema>;
export type SetGreenFeeOverrideRequest = z.infer<typeof setGreenFeeOverrideRequestSchema>;
export type GreenFeeOverrideResponse = z.infer<typeof greenFeeOverrideResponseSchema>;
export type SetTeeTimeOverrideRequest = z.infer<typeof setTeeTimeOverrideRequestSchema>;
export type TeeTimeOverrideResponse = z.infer<typeof teeTimeOverrideResponseSchema>;
