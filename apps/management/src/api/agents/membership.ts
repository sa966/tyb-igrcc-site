import { apiClient, publicApiClient } from '../client';
import { toCamelCaseDeep } from '@/lib/case';
import type { MemberChangeFields, MemberChangeKind, MemberChangeRequest, PublicPlan } from '@/api/schemas/membership.schema';
import {
  getMembershipPlansParamsSchema,
  getMembershipPlansResponseSchema,
  createMembershipPlanRequestSchema,
  createMembershipPlanResponseSchema,
  uploadMembershipFormResponseSchema,
  importMembershipsRequestSchema,
  importMembershipsResponseSchema,
  getMembershipAccountsParamsSchema,
  getMembershipAccountsResponseSchema,
  getMembershipAccountResponseSchema,
  type GetMembershipPlansParams,
  type GetMembershipPlansResponse,
  type CreateMembershipPlanRequest,
  type CreateMembershipPlanResponse,
  type UploadMembershipFormResponse,
  type ImportMembershipsRequest,
  type ImportMembershipsResponse,
  type GetMembershipAccountsParams,
  type GetMembershipAccountsResponse,
  type GetMembershipAccountResponse,
  type MembershipAccount,
  type MembershipPlan,
  cancelMembershipRequestSchema,
  cancelMembershipResponseSchema,
  type CancelMembershipRequest,
  type CancelMembershipResponse,
  createManualMembershipRequestSchema,
  createManualMembershipResponseSchema,
  type CreateManualMembershipRequest,
  type CreateManualMembershipResponse,
  deleteMembershipAccountParamsSchema,
  deleteMembershipAccountResponseSchema,
  deleteMembershipPlanParamsSchema,
  deleteMembershipPlanResponseSchema,
  type DeleteMembershipAccountParams,
  type DeleteMembershipAccountResponse,
  type DeleteMembershipPlanParams,
  type DeleteMembershipPlanResponse,
  type PublicGolferCompareData,
  type PublicMemberDetail,
  type PublicGolferRankResponse,
  getPublicGolferRanksParamsSchema,
  type GetPublicGolferRanksParams,
  subscribeMembershipRequestSchema,
  type SubscribeMembershipRequest,
  type SubscribeMembershipResponse,
  subscribeMembershipResponseSchema,
  confirmMembershipPaymentRequestSchema,
  type ConfirmMembershipPaymentRequest,
  type ConfirmMembershipPaymentResponse,
  confirmMembershipPaymentResponseSchema,
  searchMembersParamsSchema,
  type SearchMembersParams,
  type SearchMembersResponse,
  searchMembersResponseSchema,
  membershipAccountSchema,
  updatePublicMemberRequestSchema,
  type UpdatePublicMemberRequest,
  type UpdatePublicMemberResponse,
  updatePublicMemberResponseSchema,
  deleteMembershipHistoryRequestSchema,
  type DeleteMembershipHistoryRequest,
  type DeleteMembershipHistoryResponse,
  deleteMembershipHistoryResponseSchema,
} from '../schemas/membership.schema';

export type MembershipPlansResult = {
  items: MembershipPlan[];
  raw: GetMembershipPlansResponse;
};

export type MembershipAccountsResult = {
  items: MembershipAccount[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
  raw: GetMembershipAccountsResponse;
};

/**
 * Get membership plans (management endpoint)
 */
export const getMembershipPlans = async (params?: GetMembershipPlansParams): Promise<MembershipPlansResult> => {
  const validatedParams = params ? getMembershipPlansParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(key, String(value));
    }
  });
  
  const url = `/membership_plans${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetMembershipPlansResponse>(url);
  const parsed = getMembershipPlansResponseSchema.parse(response.data);
  const items = Array.isArray(parsed.membership_plans)
    ? parsed.membership_plans
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  return {
    items,
    raw: parsed,
  };
};

/**
 * Create membership plan (management endpoint)
 */
export const createMembershipPlan = async (data: CreateMembershipPlanRequest): Promise<CreateMembershipPlanResponse> => {
  const validatedData = createMembershipPlanRequestSchema.parse(data);
  const response = await apiClient.post<CreateMembershipPlanResponse>('/membership_plans', validatedData);
  return createMembershipPlanResponseSchema.parse(response.data);
};

export interface RenewalSettings {
  paymentsEnabled: boolean;
  deadline: string;
  reminderIntervalDays: number;
  remindersEnabled: boolean;
  message: string;
  messageAfterDeadline: string;
  preview?: string;
}

const toRenewalSettings = (raw: Record<string, unknown>): RenewalSettings => ({
  paymentsEnabled: raw.payments_enabled !== false,
  deadline: String(raw.deadline ?? ''),
  reminderIntervalDays: Number(raw.reminder_interval_days ?? 7),
  remindersEnabled: raw.reminders_enabled !== false,
  message: String(raw.message ?? ''),
  messageAfterDeadline: String(raw.message_after_deadline ?? ''),
  preview: typeof raw.preview === 'string' ? raw.preview : undefined,
});

/** The annual-subscription deadline, reminder interval and messages. */
export const getRenewalSettings = async (): Promise<RenewalSettings> => {
  const res = await apiClient.get('/memberships/renewal-settings/');
  return toRenewalSettings((res.data?.data ?? res.data) as Record<string, unknown>);
};

export const updateRenewalSettings = async (data: Partial<RenewalSettings>): Promise<RenewalSettings> => {
  const res = await apiClient.put('/memberships/renewal-settings/', {
    ...(data.paymentsEnabled !== undefined ? { payments_enabled: data.paymentsEnabled } : {}),
    ...(data.deadline !== undefined ? { deadline: data.deadline } : {}),
    ...(data.reminderIntervalDays !== undefined ? { reminder_interval_days: data.reminderIntervalDays } : {}),
    ...(data.remindersEnabled !== undefined ? { reminders_enabled: data.remindersEnabled } : {}),
    ...(data.message !== undefined ? { message: data.message } : {}),
    ...(data.messageAfterDeadline !== undefined ? { message_after_deadline: data.messageAfterDeadline } : {}),
  });
  return toRenewalSettings((res.data?.data ?? res.data) as Record<string, unknown>);
};

/** Edits a plan's one-time joining fee and/or yearly subscription. */
export const updateMembershipPlanFees = async (
  planId: string,
  data: import('../schemas/membership.schema').UpdateMembershipPlanFeesRequest
): Promise<void> => {
  const { updateMembershipPlanFeesRequestSchema } = await import('../schemas/membership.schema');
  const validated = updateMembershipPlanFeesRequestSchema.parse(data);
  await apiClient.put(`/memberships/plans/${planId}/`, {
    ...(validated.basePrice !== undefined ? { base_price: validated.basePrice } : {}),
    ...(validated.recurringFee !== undefined ? { recurring_fee: validated.recurringFee } : {}),  // null removes the annual fee
  });
};

/**
 * Upload membership form template (management endpoint)
 */
export const uploadMembershipForm = async (file: File): Promise<UploadMembershipFormResponse> => {
  const formData = new FormData();
  formData.append('file', file);
  
  const response = await apiClient.post<UploadMembershipFormResponse>('/memberships/form/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
  return uploadMembershipFormResponseSchema.parse(response.data);
};

/**
 * Extract handicaps from PDF (management endpoint)
 */
export const extractHandicaps = async (file: File): Promise<{ message?: string; data?: unknown }> => {
  const formData = new FormData();
  formData.append('file', file);
  
  const response = await apiClient.post<{ message?: string; data?: unknown }>('/memberships/extract-handicaps', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
  return response.data;
};

/**
 * Import memberships (JSON format) (management endpoint)
 */
export const importMemberships = async (
  data: ImportMembershipsRequest,
  format: 'json' | 'excel' = 'json'
): Promise<ImportMembershipsResponse> => {
  if (format === 'json') {
    const validatedData = importMembershipsRequestSchema.parse(data);
    const response = await apiClient.post<ImportMembershipsResponse>(
      `/memberships/import?format=json`,
      validatedData
    );
    return importMembershipsResponseSchema.parse(response.data);
  } else {
    // Excel format requires FormData
    throw new Error('Excel import not yet implemented in this agent. Use uploadMembershipForm for file uploads.');
  }
};

/**
 * Import memberships from Excel file (management endpoint)
 * Uses XHR for progress tracking
 */
export const importMembershipsFromExcel = async (
  file: File,
  onProgress?: (progress: number) => void
): Promise<ImportMembershipsResponse> => {
  return new Promise((resolve, reject) => {
  const formData = new FormData();
  formData.append('file', file);
  
    const xhr = new XMLHttpRequest();

    // Set up progress tracking
    // Cap upload progress at 80% to leave room for server processing
    let uploadFinished = false;
    xhr.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable && onProgress) {
        const uploadPercent = (event.loaded / event.total) * 100;
        // Check if upload is complete
        if (event.loaded >= event.total && !uploadFinished) {
          uploadFinished = true;
          // Show 90% when upload completes, server is processing
          onProgress(90);
        } else if (!uploadFinished) {
          // Cap at 80% during active upload phase
          const cappedProgress = Math.min(80, Math.round(uploadPercent));
          onProgress(cappedProgress);
        }
      }
    });

    // Fallback: when upload ends, ensure we show 90% if not already set
    xhr.upload.addEventListener('loadend', () => {
      if (!uploadFinished && onProgress) {
        uploadFinished = true;
        onProgress(90);
      }
    });

    // Handle completion (both upload and processing done)
    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const response = JSON.parse(xhr.responseText);
          const parsed = importMembershipsResponseSchema.parse(response);
          // Show 100% only when everything is complete
          if (onProgress) {
            onProgress(100);
          }
          // Small delay to show 100% before resolving
          setTimeout(() => {
            resolve(parsed);
          }, 300);
        } catch (error) {
          reject(error);
        }
      } else {
        try {
          const errorResponse = JSON.parse(xhr.responseText);
          reject(new Error(errorResponse.message || `HTTP ${xhr.status}: ${xhr.statusText}`));
        } catch {
          reject(new Error(`HTTP ${xhr.status}: ${xhr.statusText}`));
        }
      }
    });

    // Handle errors
    xhr.addEventListener('error', () => {
      reject(new Error('Network error occurred during upload'));
    });

    xhr.addEventListener('abort', () => {
      reject(new Error('Upload was aborted'));
    });

    // Get API base URL
    const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL
    const url = `${API_BASE_URL}/memberships/import?format=excel`;

    xhr.open('POST', url);
    
    // Sends the HttpOnly session cookie.
    xhr.withCredentials = true;
    
    // Don't set Content-Type header - let browser set it with boundary for multipart/form-data
    xhr.send(formData);
  });
};

/**
 * Get all membership accounts (management endpoint)
 */
type PaginationMeta = {
  total?: number;
  page?: number;
  page_size?: number;
  pageSize?: number;
  total_pages?: number;
  totalPages?: number;
};

export const getMembershipAccounts = async (params?: GetMembershipAccountsParams): Promise<MembershipAccountsResult> => {
  const validatedParams = params ? getMembershipAccountsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(key, String(value));
    }
  });
  
  const url = `/memberships/accounts${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetMembershipAccountsResponse>(url);
  
  // Handle raw response data first to extract accounts/meta before schema validation
  type RawResponseData = {
    data?: unknown[] | { 
      members?: unknown[]; 
      membership_accounts?: unknown[]; 
      meta?: PaginationMeta;
    };
    membership_accounts?: unknown[];
    members?: unknown[];
    meta?: PaginationMeta;
    total?: number;
  };
  const rawData = response.data as unknown as RawResponseData;
  let rawAccounts: unknown[] = [];
  let rawMeta: PaginationMeta | null = null;
  
  // Extract data from different response structures
  if (rawData?.data) {
    if (Array.isArray(rawData.data)) {
      // Direct array: { data: [...], meta: {...} }
      rawAccounts = rawData.data;
      rawMeta = rawData.meta ?? null;
    } else if (typeof rawData.data === 'object' && rawData.data !== null && !Array.isArray(rawData.data)) {
      // Nested structure: { data: { membership_accounts: [...], meta: {...} } }
      const nestedData = rawData.data as { membership_accounts?: unknown[]; members?: unknown[]; meta?: PaginationMeta };
      rawAccounts = (nestedData.membership_accounts ?? nestedData.members ?? []) as unknown[];
      rawMeta = nestedData.meta ?? rawData.meta ?? null;
    }
  } else if (Array.isArray(rawData?.membership_accounts)) {
    // Top-level membership_accounts: { membership_accounts: [...] }
    rawAccounts = rawData.membership_accounts;
    rawMeta = rawData.meta ?? null;
  } else if (Array.isArray(rawData?.members)) {
    // Top-level members: { members: [...] }
    rawAccounts = rawData.members;
    rawMeta = rawData.meta ?? null;
  } else if (Array.isArray(rawData)) {
    // Response is directly an array
    rawAccounts = rawData;
  }
  
  // Parse each account through the schema to normalize them
  const items: MembershipAccount[] = [];
  for (const rawAccount of rawAccounts) {
    try {
      const parsedAccount = membershipAccountSchema.parse(rawAccount);
      items.push(parsedAccount);
    } catch (error) {
      console.warn('Failed to parse membership account:', rawAccount, error);
      // Continue with other accounts even if one fails
    }
  }
  
  // Extract pagination metadata
  const total = rawMeta?.total ?? rawData?.meta?.total ?? rawData?.total ?? items.length;
  const page = rawMeta?.page ?? rawData?.meta?.page ?? validatedParams.page ?? 1;
  const pageSize = rawMeta?.page_size ?? rawMeta?.pageSize ?? rawData?.meta?.page_size ?? rawData?.meta?.pageSize ?? validatedParams.page_size ?? 50;
  const totalPages = rawMeta?.total_pages ?? rawMeta?.totalPages ?? rawData?.meta?.total_pages ?? rawData?.meta?.totalPages ?? (total > 0 ? Math.ceil(total / pageSize) : 1);

  // Try to parse the full response with schema for the raw field (skip validation if it fails)
  const parseResult = getMembershipAccountsResponseSchema.safeParse(response.data);
  const parsed = parseResult.success 
    ? parseResult.data 
    : ({ 
        data: items, 
        meta: rawMeta ?? { total, page, pageSize, totalPages },
        total,
      } as GetMembershipAccountsResponse);

  return {
    items,
    total,
    page,
    pageSize,
    totalPages,
    raw: parsed,
  };
};

/**
 * Get specific membership account (management endpoint)
 */
export const getMembershipAccount = async (
  accountId: string,
  year?: string
): Promise<GetMembershipAccountResponse> => {
  type MembershipDetail = {
    account: Record<string, unknown>;
    memberships: Array<Record<string, unknown> & { plan?: Record<string, unknown> }>;
    current_membership_id?: string;
    membershipStatus?: Record<string, string>;
  };
  const response = await apiClient.get<{ data: MembershipDetail }>(
    `/memberships/accounts/${encodeURIComponent(accountId)}/`,
  );
  const details = response.data.data;
  const row = (year ? details.memberships.find((membership) => String(membership.period_year) === year) : undefined)
    ?? details.memberships.find((membership) => membership.id === details.current_membership_id)
    ?? details.memberships[0];
  return getMembershipAccountResponseSchema.parse({
    data: {
      ...details.account,
      ...row?.plan,
      ...row,
      account_id: accountId,
      display_status: row?.display_status,
      membershipStatus: details.membershipStatus,
    },
  });
};

export const cancelMembership = async (
  membershipId: string,
  payload: CancelMembershipRequest
): Promise<CancelMembershipResponse> => {
  const validated = cancelMembershipRequestSchema.parse(payload);
  const response = await apiClient.post<CancelMembershipResponse>(
    `/memberships/${membershipId}/cancel`,
    validated
  );
  return cancelMembershipResponseSchema.parse(response.data);
};

export const createManualMembership = async (
  data: CreateManualMembershipRequest
): Promise<CreateManualMembershipResponse> => {
  const validated = createManualMembershipRequestSchema.parse(data);
  const response = await apiClient.post<CreateManualMembershipResponse>(
    '/memberships/manual',
    validated
  );
  return createManualMembershipResponseSchema.parse(response.data);
};

export const deleteMembershipAccount = async (
  accountId: string,
  params?: DeleteMembershipAccountParams
): Promise<DeleteMembershipAccountResponse> => {
  const validated = params ? deleteMembershipAccountParamsSchema.parse(params) : {};
  const response = await apiClient.delete<DeleteMembershipAccountResponse>(
    `/memberships/accounts/${accountId}`,
    {
      params: {
        hardDelete: validated.hardDelete ?? false,
        deleteMemberships: validated.deleteMemberships ?? true,
      },
    }
  );
  return deleteMembershipAccountResponseSchema.parse(response.data);
};

export const updateMembershipAccount = async (
  membershipAccountId: string,
  data: import('../schemas/membership.schema').UpdateMembershipAccountRequest,
  year?: string
): Promise<import('../schemas/membership.schema').UpdateMembershipAccountResponse> => {
  const { updateMembershipAccountRequestSchema, updateMembershipAccountResponseSchema } = await import('../schemas/membership.schema');
  const validated = updateMembershipAccountRequestSchema.parse(data);
  const queryParams = new URLSearchParams();
  if (year) {
    queryParams.append('year', year);
  }
  const url = `/memberships/account-memberships/${encodeURIComponent(membershipAccountId)}/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.put<import('../schemas/membership.schema').UpdateMembershipAccountResponse>(
    url,
    validated
  );
  return updateMembershipAccountResponseSchema.parse(response.data);
};

/**
 * Delete membership history for specific years
 */
export const deleteMembershipHistory = async (
  membershipAccountId: string,
  data: DeleteMembershipHistoryRequest,
  year?: string
): Promise<DeleteMembershipHistoryResponse> => {
  const validated = deleteMembershipHistoryRequestSchema.parse(data);
  const queryParams = new URLSearchParams();
  if (year) {
    queryParams.append('year', year);
  }
  const url = `/memberships/account-memberships/${membershipAccountId}${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.delete<DeleteMembershipHistoryResponse>(
    url,
    {
      data: validated,
    }
  );
  return deleteMembershipHistoryResponseSchema.parse(response.data);
};

export const deleteMembershipPlan = async (
  planId: string,
  params?: DeleteMembershipPlanParams
): Promise<DeleteMembershipPlanResponse> => {
  const validated = params ? deleteMembershipPlanParamsSchema.parse(params) : {};
  const response = await apiClient.delete<DeleteMembershipPlanResponse>(
    `/memberships/plans/${planId}`,
    {
      params: {
        force: validated.force ?? false,
        hardDelete: validated.hardDelete ?? false,
      },
    }
  );
  return deleteMembershipPlanResponseSchema.parse(response.data);
};

/**
 * Public endpoints used by the repository view
 */
export const getPublicGolferRanks = async (params?: GetPublicGolferRanksParams): Promise<PublicGolferRankResponse> => {
  const validatedParams = params ? getPublicGolferRanksParamsSchema.parse(params) : ({} as Partial<GetPublicGolferRanksParams>);
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      // Map camelCase to snake_case for API
      const apiKey = key === 'pageSize' ? 'page_size' : key === 'orderBy' ? 'order' : key;
      queryParams.append(apiKey, String(value));
    }
  });
  
  const url = `/memberships/golfers/ranked/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<{ data?: unknown }>(url);
  const payload = response.data?.data
    ? toCamelCaseDeep<PublicGolferRankResponse>(response.data.data)
    : undefined;
  return {
    golfers: payload?.golfers ?? [],
    total: payload?.total ?? payload?.golfers?.length ?? 0,
    page: validatedParams.page ?? params?.page,
    pageSize: validatedParams.pageSize ?? validatedParams.page_size ?? params?.pageSize,
    sortBy: payload?.sortBy ?? validatedParams.sortBy,
    order: payload?.order ?? validatedParams.orderBy ?? validatedParams.order,
  };
};

export const getPublicGolferComparison = async (
  publicIdA: string,
  publicIdB: string
): Promise<PublicGolferCompareData> => {
  // Golfers are identified by their opaque public id; TYBIDs are not public.
  const response = await apiClient.get<{ data?: unknown }>(
    '/memberships/golfers/compare/',
    {
      params: {
        public_id_a: publicIdA,
        public_id_b: publicIdB,
      },
    }
  );
  if (!response.data?.data) {
    throw new Error('Comparison data unavailable');
  }
  return toCamelCaseDeep<PublicGolferCompareData>(response.data.data);
};

export const getPublicMemberByPublicId = async (publicId: string): Promise<PublicMemberDetail> => {
  const response = await publicApiClient.get<{ data?: unknown }>(
    `/memberships/public/${encodeURIComponent(publicId)}/`
  );
  if (!response.data?.data) {
    throw new Error('Member not found');
  }
  return toCamelCaseDeep<PublicMemberDetail>(response.data.data);
};

/**
 * Generate Members Information Report (management endpoint)
 * Returns JSON with fileUrl for PDF/Excel formats, or JSON data for JSON format
 * Falls back to blob if JSON response doesn't contain a URL
 */
export const generateMembersReport = async (
  params: import('../schemas/membership.schema').GenerateMembersReportParams
): Promise<Blob | { data?: { fileUrl?: string; fileName?: string; url?: string }; url?: string; fileName?: string; message?: string } | unknown> => {
  const { generateMembersReportParamsSchema } = await import('../schemas/membership.schema');
  const validatedParams = generateMembersReportParamsSchema.parse(params);
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      queryParams.append(key, String(value));
    }
  });
  
  const url = `/memberships/report/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const format = validatedParams.format ?? 'json';
  
  if (format === 'json') {
    const response = await apiClient.get<unknown>(url);
    return response.data;
  } else {
    // For PDF/Excel, try JSON first (API may return URL in JSON response)
    try {
      const response = await apiClient.get<{ data?: { fileUrl?: string; fileName?: string; url?: string }; url?: string; fileName?: string; message?: string }>(url);
      // If response contains a URL, return it
      if (response.data && typeof response.data === 'object') {
        if ('url' in response.data && response.data.url) {
          return response.data;
        }
        if ('data' in response.data && response.data.data) {
          // The API sends snake_case (file_url / file_name).
          const data = response.data.data as { file_url?: string; fileUrl?: string; url?: string };
          if (data.file_url || data.fileUrl || data.url) {
            return response.data;
          }
        }
      }
      // If no URL found but got JSON, return it anyway (might have other structure)
      return response.data;
    } catch (error) {
      // If JSON request fails (e.g., server returns blob directly), try as blob
      try {
        const response = await apiClient.get<Blob>(url, {
          responseType: 'blob',
        });
        return response.data;
      } catch {
        throw error; // Re-throw original error if blob also fails
      }
    }
  }
};

/**
 * Subscribe to a membership plan
 */
export const subscribeMembership = async (
  data: SubscribeMembershipRequest
): Promise<SubscribeMembershipResponse> => {
  const validated = subscribeMembershipRequestSchema.parse(data);
  const response = await apiClient.post<SubscribeMembershipResponse>(
    '/memberships/subscribe',
    validated
  );
  return subscribeMembershipResponseSchema.parse(response.data);
};

/**
 * Confirm membership payment
 */
export const confirmMembershipPayment = async (
  data: ConfirmMembershipPaymentRequest
): Promise<ConfirmMembershipPaymentResponse> => {
  const validated = confirmMembershipPaymentRequestSchema.parse(data);
  const response = await apiClient.post<ConfirmMembershipPaymentResponse>(
    '/memberships/payment/confirm',
    validated
  );
  return confirmMembershipPaymentResponseSchema.parse(response.data);
};

/**
 * Search members (full search)
 */
export const searchMembers = async (params: SearchMembersParams): Promise<{
  items: MembershipAccount[];
  members?: MembershipAccount[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
  raw: SearchMembersResponse;
}> => {
  const validatedParams = searchMembersParamsSchema.parse(params);
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      // Map camelCase to snake_case for API
      const apiKey = key === 'pageSize' ? 'page_size' : key;
      queryParams.append(apiKey, String(value));
    }
  });
  
  const url = `/memberships/search${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<SearchMembersResponse>(url);
  
  // Handle raw response data first to extract members/meta before schema validation
  type PaginationMeta = {
    total?: number;
    page?: number;
    page_size?: number;
    pageSize?: number;
    total_pages?: number;
    totalPages?: number;
  };
  type RawSearchResponseData = {
    data?: unknown[] | { 
      members?: unknown[]; 
      membership_accounts?: unknown[]; 
      meta?: PaginationMeta;
    };
    members?: unknown[];
    membership_accounts?: unknown[];
    meta?: PaginationMeta;
    total?: number;
  };
  const rawData = response.data as unknown as RawSearchResponseData;
  let rawMembers: unknown[] = [];
  let rawMeta: PaginationMeta | null = null;
  
  // Extract data from different response structures
  if (rawData?.data) {
    if (Array.isArray(rawData.data)) {
      // Direct array: { data: [...] }
      rawMembers = rawData.data;
      rawMeta = rawData.meta ?? null;
    } else if (typeof rawData.data === 'object' && rawData.data !== null && !Array.isArray(rawData.data)) {
      // Nested structure: { data: { members: [...], meta: {...} } }
      const nestedData = rawData.data as { members?: unknown[]; membership_accounts?: unknown[]; meta?: PaginationMeta };
      rawMembers = (nestedData.members ?? nestedData.membership_accounts ?? []) as unknown[];
      rawMeta = nestedData.meta ?? rawData.meta ?? null;
    }
  } else if (Array.isArray(rawData?.members)) {
    // Top-level members: { members: [...] }
    rawMembers = rawData.members;
    rawMeta = rawData.meta ?? null;
  } else if (Array.isArray(rawData?.membership_accounts)) {
    // Top-level membership_accounts: { membership_accounts: [...] }
    rawMembers = rawData.membership_accounts;
    rawMeta = rawData.meta ?? null;
  } else if (Array.isArray(rawData)) {
    // Response is directly an array
    rawMembers = rawData;
  }
  
  // Parse each member through the schema to normalize them
  const items: MembershipAccount[] = [];
  for (const rawMember of rawMembers) {
    try {
      const parsedMember = membershipAccountSchema.parse(rawMember);
      items.push(parsedMember);
    } catch (error) {
      console.warn('Failed to parse member:', rawMember, error);
      // Continue with other members even if one fails
    }
  }
  
  // Extract pagination metadata
  const total = rawMeta?.total ?? rawData?.meta?.total ?? rawData?.total ?? items.length;
  const page = rawMeta?.page ?? rawData?.meta?.page ?? validatedParams.page ?? 1;
  const pageSize = rawMeta?.page_size ?? rawMeta?.pageSize ?? rawData?.meta?.page_size ?? rawData?.meta?.pageSize ?? validatedParams.page_size ?? validatedParams.pageSize ?? 50;
  const totalPages = rawMeta?.total_pages ?? rawMeta?.totalPages ?? rawData?.meta?.total_pages ?? rawData?.meta?.totalPages ?? (total > 0 ? Math.ceil(total / pageSize) : 1);

  // Try to parse the full response with schema for the raw field (skip validation if it fails)
  const parseResult = searchMembersResponseSchema.safeParse(response.data);
  const raw = parseResult.success 
    ? parseResult.data 
    : ({ 
        data: { members: items, meta: rawMeta ?? { total, page, pageSize, totalPages } },
        meta: rawMeta ?? { total, page, pageSize, totalPages },
      } as SearchMembersResponse);

  return {
    items,
    total,
    page,
    pageSize,
    totalPages,
    raw,
  };
};

/**
 * Update public member profile (public endpoint, no auth required)
 */
export const updatePublicMember = async (
  tybId: string,
  data: Omit<UpdatePublicMemberRequest, 'tybId'>
): Promise<UpdatePublicMemberResponse> => {
  const validatedData = updatePublicMemberRequestSchema.parse({ ...data, tybId });
  const url = `/memberships/public/update`;
  
  // Include tybId in the request body
  const response = await publicApiClient.put<UpdatePublicMemberResponse>(url, validatedData);
  return updatePublicMemberResponseSchema.parse(response.data);
};
export type BulkRemoveMembershipInput =
  | { account_ids: string[] }
  | { all_matching: true; filters: { year?: string; status?: string; query?: string } };

/** Admin: remove the membership records of many members (accounts are kept). */
export const bulkRemoveMembership = async (
  input: BulkRemoveMembershipInput,
): Promise<{ members: number; memberships_removed: number; message?: string }> => {
  const response = await apiClient.post<{ data?: { members: number; memberships_removed: number }; message?: string }>(
    "/memberships/accounts/bulk-remove-membership/",
    input,
  );
  return { members: response.data?.data?.members ?? 0, memberships_removed: response.data?.data?.memberships_removed ?? 0, message: response.data?.message };
};

const CHANGE_FIELD_KEYS: Record<keyof MemberChangeFields, string> = {
  title: "title",
  firstName: "first_name",
  middleName: "middle_name",
  lastName: "last_name",
  dateOfBirth: "date_of_birth",
  gender: "gender",
  handicap: "handicap",
  joinedDate: "joined_date",
  relationship: "relationship",
  membershipPlanId: "membership_plan_id",
};

/** Public repository: a member's own update (applied at once) or a new family member / colleague (staff review). */
export const submitMemberChangeRequest = async (input: {
  publicId: string;
  kind: MemberChangeKind;
  fields: MemberChangeFields;
  email: string;
  phone: string;
  photo?: File | null;
}): Promise<{ id: string; status: string; applied: boolean }> => {
  const form = changeForm(input.fields, input.email, input.phone, input.photo);
  form.append("kind", input.kind);
  const response = await publicApiClient.post<{ data?: { id: string; status: string; applied: boolean } }>(
    `/memberships/public/${encodeURIComponent(input.publicId)}/requests/`,
    form,
    { headers: { "Content-Type": "multipart/form-data" } },
  );
  return response.data?.data ?? { id: "", status: "pending", applied: false };
};

/** Public repository: a family / corporate main member adds several people at once (each waits for staff review). */
export const submitMemberAdditions = async (input: {
  publicId: string;
  people: Array<{ fields: MemberChangeFields; photo?: File | null }>;
  email: string;
  phone: string;
}): Promise<Array<{ id: string; status: string }>> => {
  const form = new FormData();
  form.append("members", JSON.stringify(input.people.map((person) => changeFields(person.fields))));
  form.append("email", input.email.trim());
  form.append("phone", input.phone.trim());
  input.people.forEach((person, index) => {
    if (person.photo) form.append(`photo_${index}`, person.photo);
  });
  const response = await publicApiClient.post<{ data?: Array<{ id: string; status: string }> }>(
    `/memberships/public/${encodeURIComponent(input.publicId)}/requests/members/`,
    form,
    { headers: { "Content-Type": "multipart/form-data" } },
  );
  return response.data?.data ?? [];
};

function changeFields(fields: MemberChangeFields): Record<string, string> {
  const changes: Record<string, string> = {};
  for (const [key, value] of Object.entries(fields)) {
    const trimmed = typeof value === "string" ? value.trim() : "";
    if (trimmed) changes[CHANGE_FIELD_KEYS[key as keyof MemberChangeFields]] = trimmed;
  }
  return changes;
}

function changeForm(fields: MemberChangeFields, email: string, phone: string, photo?: File | null): FormData {
  const form = new FormData();
  form.append("changes", JSON.stringify(changeFields(fields)));
  form.append("email", email.trim());
  form.append("phone", phone.trim());
  if (photo) form.append("photo", photo);
  return form;
}

/** Public repository: the active plans (join requests and plan corrections). */
export const getPublicPlans = async (): Promise<PublicPlan[]> => {
  const response = await publicApiClient.get<{ data?: unknown }>("/memberships/public/plans/");
  return toCamelCaseDeep<PublicPlan[]>(response.data?.data ?? []);
};

/** Public repository: someone not listed asks to be added; the club reviews it. */
export const submitJoinRequest = async (input: {
  fields: MemberChangeFields;
  email: string;
  phone: string;
  photo?: File | null;
}): Promise<{ id: string; status: string }> => {
  const response = await publicApiClient.post<{ data?: { id: string; status: string } }>(
    "/memberships/public/join/",
    changeForm(input.fields, input.email, input.phone, input.photo),
    { headers: { "Content-Type": "multipart/form-data" } },
  );
  return response.data?.data ?? { id: "", status: "pending" };
};

export type MemberChangeRequestStatus = "pending" | "approved" | "rejected" | "all";
export type MemberChangeRequestKind = MemberChangeKind | "all";

export type MemberChangeRequestParams = {
  status?: MemberChangeRequestStatus;
  kind?: MemberChangeRequestKind;
  q?: string;
  /** YYYY-MM-DD, inclusive. */
  dateFrom?: string;
  dateTo?: string;
  sort?: "newest" | "oldest";
  page?: number;
  pageSize?: number;
};

export type MemberChangeRequestsPage = { items: MemberChangeRequest[]; total: number; page: number; pageSize: number };

export const getMemberChangeRequests = async (params: MemberChangeRequestParams = {}): Promise<MemberChangeRequestsPage> => {
  const page = params.page ?? 1;
  const pageSize = params.pageSize ?? 25;
  const response = await apiClient.get<{ data?: unknown }>("/memberships/change-requests/", {
    params: {
      status: params.status ?? "pending",
      kind: params.kind && params.kind !== "all" ? params.kind : undefined,
      q: params.q || undefined,
      date_from: params.dateFrom || undefined,
      date_to: params.dateTo || undefined,
      sort: params.sort,
      page,
      page_size: pageSize,
    },
  });
  const data = toCamelCaseDeep<{ items?: MemberChangeRequest[]; total?: number; page?: number; pageSize?: number }>(
    response.data?.data ?? {},
  );
  return { items: data.items ?? [], total: data.total ?? 0, page: data.page ?? page, pageSize: data.pageSize ?? pageSize };
};

export const reviewMemberChangeRequest = async (input: {
  id: string;
  decision: "approve" | "reject";
  note?: string;
}): Promise<{ status: string }> => {
  const response = await apiClient.post<{ data?: { status: string } }>(
    `/memberships/change-requests/${input.id}/${input.decision}/`,
    { note: input.note?.trim() || undefined },
  );
  return response.data?.data ?? { status: input.decision === "approve" ? "approved" : "rejected" };
};


/** Staff: lock a member's repository profile, or unlock it for one more update. */
export const setRepositoryLock = async (accountId: string, locked: boolean): Promise<void> => {
  await apiClient.post(`/memberships/change-requests/accounts/${accountId}/${locked ? "lock" : "unlock"}/`);
};

export type SubscriptionCheckout = {
  paymentReference: string;
  authorizationUrl: string;
  totalAmount: number;
  years: number[];
};

type SubscriptionCheckoutOptions = {
  plan: { id: string; name: string } | null;
  annualFee: number | null;
  payableYears: number[];
  outstandingYears: number[];
  defaultYear: number;
  canPay: boolean;
  reason: string | null;
};

export async function getSubscriptionCheckoutOptions(accountId: string): Promise<SubscriptionCheckoutOptions> {
  const response = await apiClient.get("/memberships/pay-for-member/options/", {
    params: { member_id: accountId },
  });
  return toCamelCaseDeep<SubscriptionCheckoutOptions>(response.data.data);
}

export async function startSubscriptionCheckout(accountId: string, years: number[], checkoutKey: string): Promise<SubscriptionCheckout> {
  const response = await apiClient.post(`/memberships/accounts/${encodeURIComponent(accountId)}/subscription-checkout/`, {
    years,
    checkout_key: checkoutKey,
  });
  const checkout = toCamelCaseDeep<SubscriptionCheckout>(response.data.data);
  const url = new URL(checkout.authorizationUrl);
  if (url.protocol !== "https:" || url.hostname !== "checkout.paystack.com") {
    throw new Error("Paystack returned an invalid checkout link.");
  }
  return checkout;
}

export async function verifySubscriptionCheckout(accountId: string, paymentReference: string): Promise<string> {
  const response = await apiClient.post<{ data: { status: string } }>(
    `/memberships/accounts/${encodeURIComponent(accountId)}/subscription-checkout/verify/`,
    { payment_reference: paymentReference },
  );
  return response.data.data.status;
}
