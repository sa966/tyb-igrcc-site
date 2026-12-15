import { apiClient } from "../client";
import {
  connectionRequestPayloadSchema,
  createAccountRequestSchema,
  createAccountResponseSchema,
  getAccountEquipmentsResponseSchema,
  getAccountGalleryResponseSchema,
  getAccountMembershipsResponseSchema,
  getAccountProfileResponseSchema,
  getAccountRoundsResponseSchema,
  getAccountStatsResponseSchema,
  getAccountsParamsSchema,
  getAccountsResponseSchema,
  getConnectionRequestsResponseSchema,
  getRoundInvitesResponseSchema,
  getAccountBookingsResponseSchema,
  getAccountConnectionsResponseSchema,
  galleryItemSchema,
  setGalleryImageRequestSchema,
  simpleMessageResponseSchema,
  updateAccountRequestSchema,
  updateAccountResponseSchema,
  type Account,
  type CreateAccountRequest,
  type CreateAccountResponse,
  type GalleryItem,
  type GetAccountConnectionsResponse,
  type GetAccountEquipmentsResponse,
  type GetAccountBookingsResponse,
  type GetAccountMembershipsResponse,
  type GetAccountProfileResponse,
  type GetAccountRoundsResponse,
  type GetAccountStatsResponse,
  type GetAccountsParams,
  type GetAccountsResponse,
  type GetConnectionRequestsResponse,
  type GetRoundInvitesResponse,
  type UpdateAccountRequest,
  type UpdateAccountResponse,
} from "../schemas/accounts.schema";

export type AccountsListResult = {
  items: Account[];
  total: number;
  page: number;
  pageSize: number;
  raw: GetAccountsResponse;
};

const DEFAULT_PAGE_SIZE = 25;

type QueryRecord = Record<string, string | number | boolean | undefined | null>;

const buildQueryString = (params?: QueryRecord) => {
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

const buildFileFormData = (files: Array<File | Blob>) => {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  return formData;
};

/**
 * Get all accounts (management endpoint)
 */
export const getAccounts = async (params?: GetAccountsParams): Promise<AccountsListResult> => {
  const validatedParams = params ? getAccountsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(key, String(value));
    }
  });

  const url = `/accounts${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get(url);
  const parsed = getAccountsResponseSchema.parse(response.data);
  const items = Array.isArray(parsed.accounts)
    ? parsed.accounts
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  // Extract pagination from meta object first, then fallback to top-level fields
  const meta = parsed.meta;
  const total = meta?.total ?? parsed.total ?? items.length;
  const page = meta?.page ?? parsed.page ?? validatedParams.page ?? 1;
  const pageSize = meta?.pageSize ?? meta?.page_size ?? parsed.pageSize ?? validatedParams.pageSize ?? DEFAULT_PAGE_SIZE;

  return {
    items,
    total,
    page,
    pageSize,
    raw: parsed,
  };
};

/**
 * Update account by ID (management endpoint)
 */
export const updateAccount = async (
  accountId: string,
  data: UpdateAccountRequest
): Promise<UpdateAccountResponse & { setPasswordEmailSent?: boolean }> => {
  const validatedData = updateAccountRequestSchema.parse(data);
  const response = await apiClient.put<UpdateAccountResponse>(`/accounts/${accountId}`, validatedData);
  // Set when the account was made staff/marshal/admin and had no password yet.
  const sent = (response.data as { data?: { set_password_email_sent?: boolean } }).data?.set_password_email_sent;
  return { ...updateAccountResponseSchema.parse(response.data), setPasswordEmailSent: sent };
};

/**
 * Create a new account with an explicit account type (admin only).
 */
export const createAccount = async (
  data: CreateAccountRequest
): Promise<CreateAccountResponse> => {
  const validatedData = createAccountRequestSchema.parse(data);
  const response = await apiClient.post<CreateAccountResponse>(`/accounts/create`, validatedData);
  return createAccountResponseSchema.parse(response.data);
};

/**
 * Get account profile by ID
 */
export const getAccountProfile = async (accountId?: string): Promise<GetAccountProfileResponse> => {
  const url = accountId ? `/accounts/profile?accountId=${accountId}` : '/accounts/profile';
  const response = await apiClient.get<GetAccountProfileResponse>(url);
  return getAccountProfileResponseSchema.parse(response.data);
};

/**
 * Get account statistics (management endpoint)
 */
export const getAccountStats = async (accountId: string): Promise<GetAccountStatsResponse> => {
  const response = await apiClient.get<GetAccountStatsResponse>(`/accounts/statistics?accountId=${accountId}`);
  return getAccountStatsResponseSchema.parse(response.data);
};

/**
 * Get account connections (management endpoint)
 */
export const getAccountConnections = async (accountId: string): Promise<GetAccountConnectionsResponse> => {
  const response = await apiClient.get<GetAccountConnectionsResponse>(`/accounts/connections?accountId=${accountId}`);
  return getAccountConnectionsResponseSchema.parse(response.data);
};

/**
 * Get account rounds (management endpoint)
 */
export const getAccountRounds = async (accountId: string): Promise<GetAccountRoundsResponse> => {
  const response = await apiClient.get<GetAccountRoundsResponse>(`/accounts/rounds?accountId=${accountId}`);
  return getAccountRoundsResponseSchema.parse(response.data);
};

/**
 * Get account bookings (management endpoint)
 */
export const getAccountBookings = async (accountId: string): Promise<GetAccountBookingsResponse> => {
  const response = await apiClient.get<GetAccountBookingsResponse>(`/accounts/bookings?accountId=${accountId}`);
  return getAccountBookingsResponseSchema.parse(response.data);
};

/**
 * Get account memberships (management endpoint)
 */
export const getAccountMemberships = async (accountId: string): Promise<GetAccountMembershipsResponse> => {
  const response = await apiClient.get<GetAccountMembershipsResponse>(`/accounts/memberships?accountId=${accountId}`);
  return getAccountMembershipsResponseSchema.parse(response.data);
};

/**
 * Upload profile image (management endpoint)
 */
export const uploadProfileImage = async (files: Array<File | Blob>): Promise<GalleryItem[]> => {
  const response = await apiClient.post("/accounts/profile/upload", buildFileFormData(files), {
    headers: { "Content-Type": "multipart/form-data" },
  });
  const data = response.data?.data ?? response.data;
  const items = Array.isArray(data) ? data : data ? [data] : [];
  return items.map((item) => galleryItemSchema.parse(item));
};

/**
 * Upload gallery image(s)
 */
export const uploadAccountGallery = async (files: Array<File | Blob>): Promise<GalleryItem[]> => {
  const response = await apiClient.post("/accounts/gallery/upload", buildFileFormData(files), {
    headers: { "Content-Type": "multipart/form-data" },
  });
  const data = response.data?.data ?? response.data;
  const items = Array.isArray(data) ? data : data ? [data] : [];
  return items.map((item) => galleryItemSchema.parse(item));
};

/**
 * Set gallery image as profile.
 */
export const setGalleryImageAsProfile = async (mediaId: string) => {
  const payload = setGalleryImageRequestSchema.parse({ mediaId });
  const response = await apiClient.post("/accounts/profile/set-gallery-image", payload);
  return simpleMessageResponseSchema.parse(response.data);
};

/**
 * Get account gallery items
 */
export const getAccountGallery = async (params?: { accountId?: string; isPublic?: boolean }): Promise<GalleryItem[]> => {
  const response = await apiClient.get(`/accounts/gallery${buildQueryString(params)}`);
  const parsed = getAccountGalleryResponseSchema.parse(response.data);
  return parsed.data ?? parsed.gallery ?? [];
};

/**
 * Send connection request
 */
export const sendConnectionRequest = async (friendId: string) => {
  const payload = connectionRequestPayloadSchema.parse({ friendId });
  const response = await apiClient.post("/accounts/connections", payload);
  return simpleMessageResponseSchema.parse(response.data);
};

/**
 * Get connection requests
 */
export const getConnectionRequests = async (accountId?: string): Promise<GetConnectionRequestsResponse> => {
  const query = buildQueryString({ accountId });
  const response = await apiClient.get(`/accounts/connection-requests${query}`);
  return getConnectionRequestsResponseSchema.parse(response.data);
};

/**
 * Accept connection request
 */
export const acceptConnectionRequest = async (requestId: string) => {
  const response = await apiClient.post(`/accounts/connection-requests/${requestId}/accept`);
  return simpleMessageResponseSchema.parse(response.data);
};

/**
 * Decline connection request
 */
export const declineConnectionRequest = async (requestId: string) => {
  const response = await apiClient.post(`/accounts/connection-requests/${requestId}/decline`);
  return simpleMessageResponseSchema.parse(response.data);
};

/**
 * Delete connection
 */
export const deleteConnection = async (connectionId: string) => {
  const response = await apiClient.delete(`/accounts/connections/${connectionId}`);
  return simpleMessageResponseSchema.parse(response.data);
};

/**
 * Get round invites
 */
export const getRoundInvites = async (accountId?: string): Promise<GetRoundInvitesResponse> => {
  const response = await apiClient.get(`/accounts/round-invites${buildQueryString({ accountId })}`);
  return getRoundInvitesResponseSchema.parse(response.data);
};

/**
 * Get account equipments
 */
export const getAccountEquipments = async (accountId: string): Promise<GetAccountEquipmentsResponse> => {
  const response = await apiClient.get(`/accounts/equipments${buildQueryString({ accountId })}`);
  return getAccountEquipmentsResponseSchema.parse(response.data);
};

/**
 * Delete account (management endpoint)
 */
export const deleteAccount = async (accountId: string) => {
  const response = await apiClient.delete(`/accounts/${accountId}`);
  return simpleMessageResponseSchema.parse(response.data);
};

export type ResetPasswordMode = "email" | "manual";
export type ResetPasswordResult = { email_sent?: boolean; temporary_password?: string };

/**
 * Admin password reset: signs the person out everywhere. "email" sends the new
 * password to them; "manual" returns it once for staff to pass on.
 */
export const resetAccountPassword = async (
  accountId: string,
  mode: ResetPasswordMode
): Promise<ResetPasswordResult> => {
  const response = await apiClient.post<{ data?: ResetPasswordResult }>(`/accounts/${accountId}/reset-password/`, { mode });
  return response.data.data ?? {};
};
