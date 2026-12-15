import { apiClient } from '../client';
import {
  generateTeeTimesRequestSchema,
  generateTeeTimesResponseSchema,
  teeTimeRequestSchema,
  teeTimeUpdateSchema,
  getTeeTimesParamsSchema,
  getTeeTimesResponseSchema,
  getTeeTimeResponseSchema,
  getBookingsParamsSchema,
  getBookingsResponseSchema,
  getBookingResponseSchema,
  cancelBookingRequestSchema,
  cancelBookingResponseSchema,
  applyClosureRequestSchema,
  applyClosureResponseSchema,
  closureSummarySchema,
  cleanupExpiredBookingsResponseSchema,
  syncTeeTimePricingResponseSchema,
  bulkTeeTimePricingRequestSchema,
  bulkTeeTimePricingResponseSchema,
  starterBookingRequestSchema,
  starterBookingResponseSchema,
  starterCheckInRequestSchema,
  starterCheckInResponseSchema,
  getStarterBookingsParamsSchema,
  getStarterBookingsResponseSchema,
  type GenerateTeeTimesRequest,
  type GenerateTeeTimesResponse,
  type TeeTime,
  type TeeTimeRequest,
  type GetTeeTimesParams,
  type GetTeeTimesResponse,
  type GetTeeTimeResponse,
  type GetBookingsParams,
  type GetBookingsResponse,
  type GetBookingResponse,
  type CancelBookingRequest,
  type CancelBookingResponse,
  type ApplyClosureRequest,
  type ApplyClosureResponse,
  type ClosureSummary,
  type CleanupExpiredBookingsResponse,
  type SyncTeeTimePricingResponse,
  type BulkTeeTimePricingRequest,
  type BulkTeeTimePricingResult,
  type StarterBookingRequest,
  type StarterBookingResponse,
  type StarterCheckInRequest,
  type StarterCheckInResponse,
  type GetStarterBookingsParams,
  type GetStarterBookingsResponse,
} from '../schemas/tee-times.schema';
export type TeeTimesListResult = {
  items: TeeTime[];
  total: number;
  page: number;
  pageSize: number;
  raw: GetTeeTimesResponse;
};

const DEFAULT_PAGE_SIZE = 25;


/**
 * Generate multiple tee times (management endpoint)
 */
export const generateTeeTimes = async (data: GenerateTeeTimesRequest): Promise<GenerateTeeTimesResponse> => {
  const validatedData = generateTeeTimesRequestSchema.parse(data);
  const response = await apiClient.post<GenerateTeeTimesResponse>('/tee_times/generate', validatedData);
  return generateTeeTimesResponseSchema.parse(response.data);
};

/**
 * Create a single tee time (management endpoint)
 */
export const createTeeTime = async (data: TeeTimeRequest): Promise<GetTeeTimeResponse> => {
  const validatedData = teeTimeRequestSchema.parse(data);
  const response = await apiClient.post<GetTeeTimeResponse>('/tee_times/schedule/', validatedData);
  return getTeeTimeResponseSchema.parse(response.data);
};

/**
 * Update tee time by ID (management endpoint)
 */
export const updateTeeTime = async (
  id: string,
  data: Partial<TeeTimeRequest>,
): Promise<GetTeeTimeResponse & { closure?: ClosureSummary }> => {
  const validatedData = teeTimeUpdateSchema.parse(data);
  const response = await apiClient.put<GetTeeTimeResponse>(`/tee_times/${id}`, validatedData);
  const parsed = getTeeTimeResponseSchema.parse(response.data);
  // Cancelling a slot cancels + wallet-refunds its bookings; the API attaches
  // that summary to the updated row.
  const rawClosure = (response.data as { data?: { closure?: unknown } } | undefined)?.data?.closure;
  const closure = rawClosure ? closureSummarySchema.safeParse(rawClosure) : null;
  return { ...parsed, closure: closure?.success ? closure.data : undefined };
};

/**
 * Get tee times with filters (management endpoint)
 */
export const getTeeTimes = async (params?: GetTeeTimesParams): Promise<TeeTimesListResult> => {
  const validatedParams = params ? getTeeTimesParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  // The API reads snake_case query params (`start_date`, `end_date`,
  // `page_size`, ...) and silently ignores anything it does not recognise, so
  // sending camelCase here made the starters date picker a no-op: it fell back
  // to the router's default of "today onward" and returned every future date.
  const TEE_TIME_PARAM_NAMES: Record<string, string> = {
    scheduleDate: 'on',
    scheduleStatus: 'status',
    scheduleSearch: 'q',
    page: 'page',
    pageSize: 'page_size',
    isAvailable: 'is_available',
    startDate: 'start_date',
    startTime: 'start_time',
    endDate: 'end_date',
    endTime: 'end_time',
    timeSlot: 'time_slot',
  };

  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(TEE_TIME_PARAM_NAMES[key] ?? key, String(value));
    }
  });
  
  const endpoint = validatedParams.scheduleDate ? '/tee_times/schedule/' : '/tee_times';
  const url = `${endpoint}${queryParams.size ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetTeeTimesResponse>(url);
  const parsed = getTeeTimesResponseSchema.parse(response.data);
  const items = Array.isArray(parsed.tee_times)
    ? parsed.tee_times
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  // Handle both snake_case and camelCase in meta
  const meta = parsed.meta;
  const metaRecord = meta as Record<string, unknown> | undefined;
  const total = parsed.total ?? (metaRecord?.total as number | undefined) ?? items.length;
  const page = parsed.page ?? (metaRecord?.page as number | undefined) ?? validatedParams.page ?? 1;
  const pageSize = parsed.pageSize ?? (metaRecord?.pageSize as number | undefined) ?? (metaRecord?.page_size as number | undefined) ?? validatedParams.pageSize ?? DEFAULT_PAGE_SIZE;

  return {
    items,
    total,
    page,
    pageSize,
    raw: parsed,
  };
};

/**
 * Get single tee time by ID (management endpoint)
 */
export const getTeeTime = async (id: string): Promise<GetTeeTimeResponse> => {
  const response = await apiClient.get<GetTeeTimeResponse>(`/tee_times/${id}`);
  return getTeeTimeResponseSchema.parse(response.data);
};

/**
 * Get all bookings (management endpoint)
 */
export const getBookings = async (params?: GetBookingsParams): Promise<GetBookingsResponse> => {
  const validatedParams = params ? getBookingsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  
  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(key, String(value));
    }
  });
  
  const url = `/tee_times/bookings${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetBookingsResponse>(url);
  return getBookingsResponseSchema.parse(response.data);
};

/**
 * Get single booking by ID (management endpoint)
 */
export const getBooking = async (id: string): Promise<GetBookingResponse> => {
  const response = await apiClient.get<GetBookingResponse>(`/tee_times/bookings/${id}`);
  return getBookingResponseSchema.parse(response.data);
};

/**
 * Cancel booking by ID (management endpoint)
 */
export const cancelBooking = async (id: string, data: CancelBookingRequest): Promise<CancelBookingResponse> => {
  const validatedData = cancelBookingRequestSchema.parse(data);
  const response = await apiClient.post<CancelBookingResponse>(`/tee_times/bookings/${id}/cancel`, validatedData);
  return cancelBookingResponseSchema.parse(response.data);
};

/**
 * What cancelling a booking now would do (GET /tee_times/bookings/{id}/cancellation/):
 * whether it's paid, refund-eligible, and the club's free-cancellation window.
 */
export interface BookingCancellationQuote {
  booking_id: string;
  can_cancel: boolean;
  blocked_reason?: string | null;
  staff_override_possible?: boolean;
  is_paid: boolean;
  refund_eligible: boolean;
  refundable_amount: number;
  paid_amount: number;
  within_no_refund_window: boolean;
  hours_until_tee_time?: number | null;
  free_cancellation_hours: number;
  policy_text?: string;
}

export const getBookingCancellationQuote = async (id: string): Promise<BookingCancellationQuote> => {
  const response = await apiClient.get(`/tee_times/bookings/${id}/cancellation/`);
  const body = response.data as { data?: BookingCancellationQuote } | BookingCancellationQuote;
  return ((body as { data?: BookingCancellationQuote }).data ?? body) as BookingCancellationQuote;
};

/**
 * Apply a club closure to existing bookings (admin/staff): cancels every
 * active booking on the affected future tee times and refunds paid ones in
 * full to the golfer's wallet, notifying them with the closure reason.
 */
export const applyClosure = async (data: ApplyClosureRequest): Promise<ApplyClosureResponse> => {
  const validatedData = applyClosureRequestSchema.parse(data);
  const response = await apiClient.post<ApplyClosureResponse>('/tee_times/closures/apply/', validatedData);
  return applyClosureResponseSchema.parse(response.data);
};

/**
 * Confirm booking payment (management endpoint)
 */
export const confirmBookingPayment = async (bookingId: string): Promise<{ message?: string; success?: boolean }> => {
  const response = await apiClient.post(`/tee_times/bookings/${bookingId}/confirm-payment`);
  return response.data;
};

/**
 * Cleanup expired bookings (management endpoint)
 */
export const cleanupExpiredBookings = async (): Promise<CleanupExpiredBookingsResponse> => {
  const response = await apiClient.post<CleanupExpiredBookingsResponse>('/tee_times/cleanup-expired');
  return cleanupExpiredBookingsResponseSchema.parse(response.data);
};

/**
 * Push current settings pricing onto already-generated, unbooked, future
 * tee times for each weekday (management endpoint).
 */
export const syncTeeTimePricing = async (): Promise<SyncTeeTimePricingResponse> => {
  const response = await apiClient.put<SyncTeeTimePricingResponse>('/tee_times/sync-pricing');
  return syncTeeTimePricingResponseSchema.parse(response.data);
};

/**
 * Reprice existing tee times in a date + time range (admin/staff). With
 * dry_run the API only counts matches. Bookings keep the price already paid;
 * updated slots are marked as manual overrides so settings sync skips them.
 */
export const bulkUpdateTeeTimePricing = async (
  data: BulkTeeTimePricingRequest,
): Promise<BulkTeeTimePricingResult> => {
  const validatedData = bulkTeeTimePricingRequestSchema.parse(data);
  const response = await apiClient.post('/tee_times/bulk-pricing/', validatedData);
  return bulkTeeTimePricingResponseSchema.parse(response.data);
};

/**
 * Starter book tee time (management endpoint)
 */
export const starterBook = async (
  teeTimeId: string,
  data: StarterBookingRequest,
): Promise<StarterBookingResponse> => {
  const validatedData = starterBookingRequestSchema.parse(data);
  const response = await apiClient.post<StarterBookingResponse>(
    `/tee_times/${teeTimeId}/starter/book`,
    validatedData,
  );
  return starterBookingResponseSchema.parse(response.data);
};

export type TeeTimeQuoteSeat = { position: number; price_tier: "member" | "non_member" | "override"; price: number };
export type TeeTimeQuote = { total: number; seats: TeeTimeQuoteSeat[] };

/** The server's price for booking this tee time for `accountId` as the
 *  booker (their seat at their own rate, extra walk-in seats non-member):
 *  exactly what the walk-in booking will take from their wallet. */
export const getTeeTimeQuote = async (teeTimeId: string, accountId: string, players: number): Promise<TeeTimeQuote> => {
  const response = await apiClient.get<{ data: TeeTimeQuote }>(`/tee_times/${teeTimeId}/quote/`, {
    params: { account_id: accountId, players },
  });
  const data = response.data.data;
  return { total: Number(data.total), seats: (data.seats ?? []).map((s) => ({ ...s, price: Number(s.price) })) };
};

/**
 * Get starter bookings (management endpoint) -- by participant identifier,
 * by tee date, or both. At least one of identifier/teeDate is expected by
 * the caller; the backend will happily return everything if neither is set.
 */
export const getStarterBookings = async (
  params: GetStarterBookingsParams,
): Promise<GetStarterBookingsResponse> => {
  const validatedParams = getStarterBookingsParamsSchema.parse(params);
  const query = new URLSearchParams();
  if (validatedParams.identifier) query.set("identifier", validatedParams.identifier);
  if (validatedParams.teeDate) query.set("tee_date", validatedParams.teeDate);
  if (validatedParams.checkedIn !== undefined) {
    query.set("checked_in", String(validatedParams.checkedIn));
  }
  const response = await apiClient.get<GetStarterBookingsResponse>(
    `/tee_times/starter/bookings?${query.toString()}`,
  );
  return getStarterBookingsResponseSchema.parse(response.data);
};

/** Charges the seat's member/non-member difference to the booker's TYB wallet. */
export type CollectSeatDifferenceInput = {
  position: number;
  note?: string;
};

/**
 * The named member on a member-priced seat isn't here: collect the
 * difference (non-member minus member price). Recorded as a manual payment
 * linked to the booking; the seat is re-marked non-member.
 */
export const collectSeatDifference = async (
  bookingId: string,
  input: CollectSeatDifferenceInput,
): Promise<{ amount: number; payment_reference?: string | null }> => {
  const response = await apiClient.post(
    `/tee_times/bookings/${bookingId}/starter/collect-difference/`,
    input,
  );
  const data = (response.data as { data?: { amount?: unknown; payment_reference?: unknown } })?.data ?? {};
  return {
    amount: Number(data.amount ?? 0),
    payment_reference: typeof data.payment_reference === "string" ? data.payment_reference : null,
  };
};

/**
 * Starter check-in booking (management endpoint)
 */
export async function verifyStarterBookingPayment(bookingId: string): Promise<string> {
  const response = await apiClient.post<{ data: { status: string } }>(
    `/tee_times/bookings/${encodeURIComponent(bookingId)}/starter/verify-payment/`,
  );
  return response.data.data.status;
}

export const starterCheckIn = async (
  bookingId: string,
  data: StarterCheckInRequest,
): Promise<StarterCheckInResponse> => {
  const validatedData = starterCheckInRequestSchema.parse(data);
  const response = await apiClient.post<StarterCheckInResponse>(
    `/tee_times/bookings/${bookingId}/starter/check-in`,
    validatedData,
  );
  return starterCheckInResponseSchema.parse(response.data);
};

