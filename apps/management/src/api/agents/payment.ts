import { apiClient } from "../client";
import {
  basicPaymentMessageSchema,
  createManualPaymentRequestSchema,
  createPaymentAccountRequestSchema,
  createPaymentSplitRuleRequestSchema,
  createPaymentSplitRuleResponseSchema,
  createPaymentTypeRequestSchema,
  getBanksResponseSchema,
  getPaymentAccountResponseSchema,
  getPaymentAccountSummaryResponseSchema,
  getPaymentAccountsResponseSchema,
  getPaymentAllocationsResponseSchema,
  getPaymentSplitRulesParamsSchema,
  getPaymentSplitRulesResponseSchema,
  getPaymentStatementsParamsSchema,
  getPaymentStatementsResponseSchema,
  getPaymentStatusResponseSchema,
  getPaymentTypesResponseSchema,
  getPaymentsParamsSchema,
  getPaymentsResponseSchema,
  manualPaymentResponseSchema,
  paymentAccountSchema,
  paymentSplitRuleSchema,
  normalizedPaymentTypeSchema,
  verifyPaymentResponseSchema,
  setGreenFeeOverrideRequestSchema,
  greenFeeOverrideResponseSchema,
  setTeeTimeOverrideRequestSchema,
  teeTimeOverrideResponseSchema,
  updatePaymentAccountRequestSchema,
  updatePaymentSplitRuleRequestSchema,
  type CreateManualPaymentRequest,
  type CreatePaymentAccountRequest,
  type CreatePaymentSplitRuleRequest,
  type CreatePaymentSplitRuleResponse,
  type CreatePaymentTypeRequest,
  type GetPaymentStatementsParams,
  type GetPaymentSplitRulesParams,
  type GetPaymentsParams,
  type GetPaymentsResponse,
  type GetPaymentStatusResponse,
  type BasicPaymentMessage,
  type Payment,
  type PaymentAccount,
  type PaymentAllocation,
  type PaymentSplitRule,
  type PaymentType,
  type VerifyPaymentResponse,
  type SetGreenFeeOverrideRequest,
  type GreenFeeOverrideResponse,
  type SetTeeTimeOverrideRequest,
  type TeeTimeOverrideResponse,
  type UpdatePaymentAccountRequest,
  type UpdatePaymentSplitRuleRequest,
} from "../schemas/payment.schema";

export type PaymentsListResult = {
  items: Payment[];
  total: number;
  page: number;
  pageSize: number;
  raw: GetPaymentsResponse;
};

const DEFAULT_PAGE_SIZE = 25;

const serializeParams = (params?: Record<string, unknown>) => {
  if (!params) return "";
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
};

/**
 * Verify payment by reference (management endpoint)
 */
export const verifyPayment = async (reference: string): Promise<VerifyPaymentResponse> => {
  const response = await apiClient.post<VerifyPaymentResponse>(`/payments/verify/${reference}`);
  return verifyPaymentResponseSchema.parse(response.data);
};

/**
 * Get payment status by reference (management endpoint)
 */
export const getPaymentStatus = async (reference: string): Promise<GetPaymentStatusResponse> => {
  const response = await apiClient.get<GetPaymentStatusResponse>(`/payments/reference/${reference}/status`);
  return getPaymentStatusResponseSchema.parse(response.data);
};

/**
 * Get every payment tied to one account (green fees, tee times, membership,
 * wallet top-ups), newest first -- the account-detail page's payment
 * history. Unlike getPayments() below, this hits a dedicated endpoint
 * instead of relying on the generic collection fallback.
 */
export const getAccountPayments = async (
  accountId: string,
  params?: { page?: number; pageSize?: number },
): Promise<Payment[]> => {
  const query = new URLSearchParams();
  query.set("page", String(params?.page ?? 1));
  query.set("page_size", String(params?.pageSize ?? 20));
  const response = await apiClient.get(`/payments/account/${accountId}/?${query.toString()}`);
  const parsed = getPaymentsResponseSchema.parse(response.data);
  return parsed.data ?? [];
};

/**
 * Get all payments (management endpoint)
 */
export const getPayments = async (params?: GetPaymentsParams): Promise<PaymentsListResult> => {
  const validatedParams = params ? getPaymentsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  if (validatedParams.page !== undefined) {
    queryParams.append('page', String(validatedParams.page));
  }
  if (validatedParams.pageSize !== undefined) {
    queryParams.append('page_size', String(validatedParams.pageSize));
  }
  if (validatedParams.status !== undefined) {
    queryParams.append('status', validatedParams.status);
  }
  if (validatedParams.search) {
    queryParams.append('search', validatedParams.search);
  }
  for (const key of ['start', 'end', 'type', 'channel'] as const) {
    if (validatedParams[key]) queryParams.append(key, validatedParams[key]);
  }

  const url = `/payments/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetPaymentsResponse>(url);
  const parsed = getPaymentsResponseSchema.parse(response.data);
  const items = Array.isArray(parsed.payments)
    ? parsed.payments
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  const total = parsed.total ?? parsed.meta?.total ?? items.length;
  const page =
    parsed.page ??
    parsed.meta?.page ??
    validatedParams.page ??
    1;
  const pageSize =
    parsed.pageSize ??
    parsed.meta?.pageSize ??
    parsed.meta?.page_size ??
    validatedParams.pageSize ??
    DEFAULT_PAGE_SIZE;

  return {
    items,
    total,
    page,
    pageSize,
    raw: parsed,
  };
};

export const getPaymentAllocations = async (paymentId: string): Promise<PaymentAllocation[]> => {
  const response = await apiClient.get(`/payments/${paymentId}/allocations`);
  const parsed = getPaymentAllocationsResponseSchema.parse(response.data);
  return parsed.data ?? parsed.allocations ?? [];
};

export const getPaymentTypes = async (): Promise<PaymentType[]> => {
  const response = await apiClient.get("/payment_types");
  const parsed = getPaymentTypesResponseSchema.parse(response.data);
  return parsed.data ?? parsed.payment_types ?? [];
};

export const createPaymentType = async (payload: CreatePaymentTypeRequest): Promise<PaymentType> => {
  const body = createPaymentTypeRequestSchema.parse(payload);
  const response = await apiClient.post("/payment_types", body);
  return normalizedPaymentTypeSchema.parse(response.data?.data ?? response.data);
};

export const getPaymentBanks = async (search?: string) => {
  const response = await apiClient.get("/payments/banks", {
    params: search ? { search } : undefined,
  });
  const parsed = getBanksResponseSchema.parse(response.data);
  return parsed.data ?? parsed.banks ?? [];
};

export const createPaymentAccount = async (payload: CreatePaymentAccountRequest): Promise<PaymentAccount> => {
  const body = createPaymentAccountRequestSchema.parse(payload);
  const response = await apiClient.post("/payments/accounts", body);
  return paymentAccountSchema.parse(response.data?.data ?? response.data);
};

export const updatePaymentAccount = async (
  accountId: string,
  payload: UpdatePaymentAccountRequest,
): Promise<PaymentAccount> => {
  const body = updatePaymentAccountRequestSchema.parse(payload);
  const response = await apiClient.put(`/payments/accounts/${accountId}`, body);
  const data = response.data?.data ?? response.data;
  try {
    return paymentAccountSchema.parse(data);
  } catch {
    return paymentAccountSchema.parse((data as { account?: unknown }).account ?? data);
  }
};

export const deletePaymentAccount = async (
  accountId: string,
  force = false,
): Promise<BasicPaymentMessage> => {
  const response = await apiClient.delete(`/payments/accounts/${accountId}`, {
    params: { force },
  });
  return basicPaymentMessageSchema.parse(response.data);
};

export const getPaymentAccounts = async (): Promise<PaymentAccount[]> => {
  const response = await apiClient.get("/payments/accounts");
  const parsed = getPaymentAccountsResponseSchema.parse(response.data);
  return parsed.data ?? parsed.accounts ?? [];
};

export const getPaymentAccount = async (accountId: string): Promise<PaymentAccount> => {
  const response = await apiClient.get(`/payments/accounts/${accountId}`);
  const parsed = getPaymentAccountResponseSchema.parse(response.data);
  return parsed.data ?? parsed.account ?? paymentAccountSchema.parse(response.data);
};

export const getPaymentAccountSummary = async (accountId: string) => {
  const response = await apiClient.get(`/payments/accounts/${accountId}/summary`);
  return getPaymentAccountSummaryResponseSchema.parse(response.data);
};

export const getPaymentStatements = async (params?: GetPaymentStatementsParams) => {
  const validated = params ? getPaymentStatementsParamsSchema.parse(params) : undefined;
  const response = await apiClient.get(`/payments/accounts/statements${serializeParams(validated)}`);
  return getPaymentStatementsResponseSchema.parse(response.data);
};

export const syncPaymentAccountWithPaystack = async (accountId: string) => {
  const response = await apiClient.post(`/payments/accounts/${accountId}/sync-paystack`);
  return basicPaymentMessageSchema.parse(response.data);
};

export const createPaymentSplitRule = async (
  payload: CreatePaymentSplitRuleRequest,
): Promise<CreatePaymentSplitRuleResponse> => {
  const body = createPaymentSplitRuleRequestSchema.parse(payload);
  const response = await apiClient.post("/payments/split-rules", body);
  const parsed = createPaymentSplitRuleResponseSchema.parse(response.data);
  return parsed;
};

export const updatePaymentSplitRule = async (
  ruleId: string,
  payload: UpdatePaymentSplitRuleRequest,
): Promise<PaymentSplitRule> => {
  const body = updatePaymentSplitRuleRequestSchema.parse(payload);
  const response = await apiClient.put(`/payments/split-rules/${ruleId}`, body);
  const data = response.data?.data ?? response.data;
  try {
    return paymentSplitRuleSchema.parse(data);
  } catch {
    return paymentSplitRuleSchema.parse((data as { rule?: unknown }).rule ?? data);
  }
};

export const deletePaymentSplitRule = async (ruleId: string) => {
  const response = await apiClient.delete(`/payments/split-rules/${ruleId}`);
  return basicPaymentMessageSchema.parse(response.data);
};

export const getPaymentSplitRules = async (
  params?: GetPaymentSplitRulesParams,
): Promise<PaymentSplitRule[]> => {
  const validated = params ? getPaymentSplitRulesParamsSchema.parse(params) : undefined;
  const query: Record<string, string | number | boolean> = {};
  if (validated?.paymentTypeId) query.payment_type_id = validated.paymentTypeId;
  if (validated?.isActive !== undefined) query.is_active = validated.isActive;
  if (validated?.groupBy) query.groupBy = validated.groupBy;
  const response = await apiClient.get("/payments/split-rules", {
    params: Object.keys(query).length ? query : undefined,
  });
  // The API returns one flat row per account; the table wants one row per payment type.
  const rows = ((response.data as { data?: unknown[] })?.data ?? []) as Record<string, unknown>[];
  const byType = new Map<string, PaymentSplitRule>();
  for (const row of rows) {
    const typeId = String(row.payment_type_id ?? row.paymentTypeId ?? "");
    const group = byType.get(typeId) ?? {
      id: String(row.id),
      paymentTypeId: typeId || undefined,
      paystackSplitCode: (row.paystack_split_code as string | null) ?? null,
      allocations: [],
      isActive: true,
    };
    group.allocations!.push({
      id: String(row.id),
      paymentAccountId: String(row.payment_account_id ?? row.paymentAccountId ?? ""),
      splitPercentage: Number(row.split_percentage ?? row.splitPercentage ?? 0),
      isPrimary: Boolean(row.is_primary ?? row.isPrimary),
    } as PaymentAllocation);
    byType.set(typeId, group);
  }
  return getPaymentSplitRulesResponseSchema.parse({ data: [...byType.values()] }).data ?? [];
};

export const createManualPayment = async (payload: CreateManualPaymentRequest) => {
  const body = createManualPaymentRequestSchema.parse(payload);
  const response = await apiClient.post("/payments/manual", body);
  try {
  return manualPaymentResponseSchema.parse(response.data);
  } catch (error) {
    // If schema validation fails but we have a successful response, return it anyway
    const responseData = response.data as Record<string, unknown>;
    if (responseData && typeof responseData === 'object' && responseData.status_code === 200) {
      return responseData as ReturnType<typeof manualPaymentResponseSchema.parse>;
    }
    throw error;
  }
};

export const setGreenFeeOverride = async (
  accountId: string,
  payload: SetGreenFeeOverrideRequest,
): Promise<GreenFeeOverrideResponse> => {
  const body = setGreenFeeOverrideRequestSchema.parse(payload);
  const response = await apiClient.put<GreenFeeOverrideResponse>(
    `/payments/green-fee-overrides/${accountId}`,
    body,
  );
  return greenFeeOverrideResponseSchema.parse(response.data);
};

export const deleteGreenFeeOverride = async (
  accountId: string,
): Promise<GreenFeeOverrideResponse> => {
  const response = await apiClient.delete<GreenFeeOverrideResponse>(
    `/payments/green-fee-overrides/${accountId}`,
  );
  return greenFeeOverrideResponseSchema.parse(response.data);
};

export const setTeeTimeOverride = async (
  accountId: string,
  payload: SetTeeTimeOverrideRequest,
): Promise<TeeTimeOverrideResponse> => {
  const body = setTeeTimeOverrideRequestSchema.parse(payload);
  const response = await apiClient.put<TeeTimeOverrideResponse>(
    `/payments/tee-time-overrides/${accountId}`,
    body,
  );
  return teeTimeOverrideResponseSchema.parse(response.data);
};

export const deleteTeeTimeOverride = async (
  accountId: string,
): Promise<TeeTimeOverrideResponse> => {
  const response = await apiClient.delete<TeeTimeOverrideResponse>(
    `/payments/tee-time-overrides/${accountId}`,
  );
  return teeTimeOverrideResponseSchema.parse(response.data);
};
