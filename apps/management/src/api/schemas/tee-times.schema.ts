import { z } from 'zod';

// Generate Tee Times Request
export const generateTeeTimesRequestSchema = z.object({
  startDate: z.string(),
  startTime: z.string(),
  endDate: z.string(),
  endTime: z.string(),
  timeIntervalMinutes: z.number().int().positive(),
  memberBasePrice: z.number().nonnegative(),
  nonMemberBasePrice: z.number().nonnegative(),
  discountPercentage: z.number().min(0).max(100).optional(),
  notes: z.string().optional(),
});

// Create/Update Tee Time Request
export const teeTimeRequestSchema = z.object({
  teeDate: z.string(),
  teeTime: z.string(),
  durationMinutes: z.number().int().positive(),
  timeSlot: z.enum(['morning', 'afternoon', 'evening']).optional(),
  maxPlayers: z.number().int().positive(),
  currentPlayers: z.number().int().nonnegative().optional(),
  memberBasePrice: z.number().nonnegative(),
  nonMemberBasePrice: z.number().nonnegative(),
  discountPercentage: z.number().min(0).max(100).optional(),
  finalPrice: z.number().nonnegative().nullable().optional(),
  isAvailable: z.boolean().optional(),
  isCancelled: z.boolean().optional(),
  /** Shown to golfers whose bookings are cancelled + refunded with the slot. */
  cancellationReason: z.string().optional(),
  notes: z.string().optional(),
  /** Ladies' morning etc. The API converts these keys to snake_case. */
  womenOnly: z.boolean().optional(),
  bandLabel: z.string().max(60).nullable().optional(),
});

export const teeTimeUpdateSchema = teeTimeRequestSchema.partial();

// The API returns tee times in snake_case (`date`, `start_time`, `capacity`,
// `booked`, `member_base_price`, ...) while the rest of the management app is
// camelCase. Without this mapping `teeTimeSchema` rejects every row -- the
// required camelCase fields are simply absent -- so `getTeeTimes` throws and
// callers fall back to an empty list ("No tee times found"). Map the known
// aliases onto the camelCase shape, tolerating either casing on input.
const TEE_TIME_FIELD_ALIASES: Record<string, string> = {
  date: 'teeDate',
  tee_date: 'teeDate',
  start_time: 'teeTime',
  tee_time: 'teeTime',
  duration_minutes: 'durationMinutes',
  time_slot: 'timeSlot',
  max_players: 'maxPlayers',
  capacity: 'maxPlayers',
  current_players: 'currentPlayers',
  booked: 'currentPlayers',
  member_base_price: 'memberBasePrice',
  non_member_base_price: 'nonMemberBasePrice',
  discount_percentage: 'discountPercentage',
  final_price: 'finalPrice',
  price: 'finalPrice',
  is_available: 'isAvailable',
  is_cancelled: 'isCancelled',
  course_closed: 'courseClosed',
  women_only: 'womenOnly',
  band_label: 'bandLabel',
  created_at: 'createdAt',
  updated_at: 'updatedAt',
};

const normalizeTeeTime = (raw: unknown): unknown => {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return raw;

  const input = raw as Record<string, unknown>;
  const output: Record<string, unknown> = { ...input };

  for (const [source, target] of Object.entries(TEE_TIME_FIELD_ALIASES)) {
    if (output[target] === undefined && input[source] !== undefined) {
      output[target] = input[source];
    }
  }

  return output;
};

// Tee Time Schema
export const teeTimeSchema = z.preprocess(
  normalizeTeeTime,
  z.object({
    id: z.string().uuid(),
    teeDate: z.string(),
    teeTime: z.string(),
    durationMinutes: z.number().int(),
    timeSlot: z.enum(['morning', 'afternoon', 'evening']).optional(),
    maxPlayers: z.number().int(),
    currentPlayers: z.number().int().optional(),
    memberBasePrice: z.number(),
    nonMemberBasePrice: z.number(),
    discountPercentage: z.number().optional(),
    finalPrice: z.number().nullable().optional(),
    isAvailable: z.boolean().optional(),
    isCancelled: z.boolean().optional(),
    courseClosed: z.boolean().optional(),
    name: z.string().optional(),
    notes: z.string().optional().nullable(),
    womenOnly: z.boolean().optional().default(false),
    bandLabel: z.string().optional().nullable(),
    createdAt: z.string().optional(),
    updatedAt: z.string().optional(),
  })
);

// Get Tee Times Query Params
export const getTeeTimesParamsSchema = z.object({
  scheduleDate: z.string().optional(),
  scheduleStatus: z.enum(["all", "open", "booked", "closed"]).optional(),
  scheduleSearch: z.string().trim().max(100).optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
  isAvailable: z.boolean().optional(),
  startDate: z.string().optional(),
  startTime: z.string().optional(),
  endDate: z.string().optional(),
  endTime: z.string().optional(),
  timeSlot: z.enum(['morning', 'afternoon', 'evening']).optional(),
});

// Get Tee Times Response
export const getTeeTimesResponseSchema = z.object({
  data: z.array(teeTimeSchema).optional(),
  tee_times: z.array(teeTimeSchema).optional(),
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
  meta: z.record(z.string(), z.unknown()).optional(),
});

// Get Tee Time Response
export const getTeeTimeResponseSchema = z.object({
  data: teeTimeSchema.optional(),
});

// Generate Tee Times Response
export const generateTeeTimesResponseSchema = z.object({
  message: z.string().optional(),
  data: z.array(teeTimeSchema).optional(),
  count: z.number().optional(),
});

// Booking Schema
export const teeTimeBookingSchema = z.object({
  id: z.string().uuid(),
  account_id: z.string().uuid().optional(),
  tee_time_id: z.string().uuid().optional(),
  players_count: z.number().int().positive().optional(),
  special_requests: z.string().optional().nullable(),
  status: z.string().optional(),
  payment_status: z.string().optional(),
  createdAt: z.string().optional(),
  updatedAt: z.string().optional(),
});

// Get Bookings Query Params
export const getBookingsParamsSchema = z.object({
  accountId: z.string().uuid().optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
});

// Get Bookings Response
export const getBookingsResponseSchema = z.object({
  data: z.array(teeTimeBookingSchema).optional(),
  bookings: z.array(teeTimeBookingSchema).optional(),
  total: z.number().optional(),
});

// Get Booking Response
export const getBookingResponseSchema = z.object({
  data: teeTimeBookingSchema.optional(),
});

// Cancel Booking Request. Staff/admin: a reason is required; refund_to_wallet
// grants (true) or withholds (false) a full wallet refund regardless of the
// golfer's 24h window; override allows cancelling after check-in / tee time.
export const cancelBookingRequestSchema = z.object({
  cancellation_reason: z.string().optional(),
  reason: z.string().optional(),
  refund_to_wallet: z.boolean().optional(),
  override: z.boolean().optional(),
  accept_no_refund: z.boolean().optional(),
});

export const cancelBookingResultSchema = z
  .object({
    booking_id: z.string().optional(),
    status: z.string().optional(),
    refunded: z.boolean().optional(),
    refund_amount: z.number().optional().nullable(),
    refund_method: z.string().optional().nullable(),
    payment_status: z.string().optional().nullable(),
    within_no_refund_window: z.boolean().optional(),
    cancellation_reason: z.string().optional().nullable(),
  })
  .passthrough();

// Cancel Booking Response
export const cancelBookingResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
  data: cancelBookingResultSchema.optional().nullable(),
});

// Closure summary: POST /tee_times/closures/apply/ (and attached to a tee
// time update that cancels the slot).
export const closureSummarySchema = z
  .object({
    reason: z.string().optional().nullable(),
    tee_times_affected: z.number().optional(),
    tee_times_cancelled: z.number().optional(),
    bookings_cancelled: z.number().optional(),
    bookings_refunded: z.number().optional(),
    refunded_total: z.number().optional(),
    failures: z.array(z.object({ booking_id: z.string(), error: z.string() }).passthrough()).optional(),
    error: z.string().optional(),
  })
  .passthrough();

export const applyClosureRequestSchema = z
  .object({
    weekday: z
      .enum(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])
      .optional(),
    start_date: z.string().optional(),
    end_date: z.string().optional(),
    reason: z.string().optional(),
  })
  .refine((v) => Boolean(v.weekday || v.start_date), {
    message: "Pick a weekday or a start date",
  });

export const applyClosureResponseSchema = z.object({
  message: z.string().optional(),
  data: closureSummarySchema.optional().nullable(),
});

// Starter Booking Request
export const starterBookingRequestSchema = z.object({
  accountId: z.string().optional(),
  tybid: z.string().optional(),
  firstName: z.string().optional(),
  lastName: z.string().optional(),
  phoneNumber: z.string().optional(),
  email: z.string().optional(),
  playersCount: z.number().int().positive().optional(),
  notes: z.string().optional(),
  specialRequests: z.string().optional(),
  autoCheckIn: z.boolean().optional(),
  checkInNotes: z.string().optional(),
});

export const starterBookingResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z
    .object({
      booking: z.any().optional(),
      payment: z.any().optional(),
      autoCheckInSkipped: z.string().optional().nullable(),
      auto_check_in_skipped: z.string().optional().nullable(),
    })
    .passthrough()
    .optional()
    .nullable(),
});

export const starterCheckInRequestSchema = z.object({
  notes: z.string().optional(),
  /** Staff/admin only: check in outside the 60-min-before / 30-min-after window. */
  force: z.boolean().optional(),
  reason: z.string().optional(),
});

export const starterCheckInResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z.any().optional(),
});

export const getStarterBookingsParamsSchema = z.object({
  identifier: z.string().optional(),
  teeDate: z.string().optional(),
  checkedIn: z.boolean().optional(),
});

// Mirrors what GET /tee_times/starter/bookings/ actually returns (camelCased
// by the backend's serialize_response) -- verified against a live response
// rather than assumed, since the previous version of this schema used a mix
// of snake_case/camelCase field names that never matched the real payload.
// The API's wire format is snake_case (serialize_response defaults to it);
// accept both and normalise onto the camelCase shape below.
const camelizeKeys = (value: unknown) => {
  if (!value || typeof value !== "object" || Array.isArray(value)) return value;
  const out: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(value as Record<string, unknown>)) {
    const camel = key.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());
    if (!(camel in out) || out[camel] === undefined) out[camel] = val;
  }
  return out;
};

/**
 * A named co-player's seat priced at the member rate (nested keys stay
 * snake_case -- camelizeKeys is shallow). If the member isn't present the
 * starter collects `difference` (non-member minus member price).
 */
export const memberPricedSeatSchema = z.object({
  position: z.coerce.number(),
  account_id: z.string(),
  member_name: z.string(),
  member_price: z.coerce.number().nullable().optional(),
  non_member_price: z.coerce.number().nullable().optional(),
  difference: z.coerce.number().nullable().optional(),
  difference_collected: z.boolean().optional().default(false),
  collection: z
    .object({
      amount: z.coerce.number().optional(),
      method: z.string().nullable().optional(),
      payment_reference: z.string().nullable().optional(),
      collected_at: z.string().nullable().optional(),
    })
    .passthrough()
    .nullable()
    .optional(),
});

export type MemberPricedSeat = z.infer<typeof memberPricedSeatSchema>;

export const starterBookingSchema = z.preprocess(camelizeKeys, z.object({
  id: z.string(),
  bookingReference: z.string().optional().nullable(),
  totalPrice: z.coerce.number().optional().nullable(),
  refundAmount: z.coerce.number().optional().nullable(),
  paymentReference: z.string().optional().nullable(),
  paymentProvider: z.string().optional().nullable(),
  isManual: z.boolean().optional().nullable(),
  starterCheckInNotes: z.string().optional().nullable(),
  cancellationReason: z.string().optional().nullable(),
  accountId: z.string().optional().nullable(),
  teeTimeId: z.string().optional().nullable(),
  playersCount: z.number().int().optional(),
  specialRequests: z.string().optional().nullable(),
  bookingStatus: z.string().optional(),
  paymentStatus: z.string().optional(),
  teeDate: z.string().optional(),
  teeTime: z.string().optional(),
  accountFirstName: z.string().optional().nullable(),
  accountLastName: z.string().optional().nullable(),
  accountEmail: z.string().optional().nullable(),
  accountUsername: z.string().optional().nullable(),
  accountTybid: z.string().optional().nullable(),
  accountPhoneNumber: z.string().optional().nullable(),
  isStarterCheckedIn: z.boolean().optional(),
  isEligibleForCheckIn: z.boolean().optional(),
  eligibilityReasons: z.array(z.string()).optional().default([]),
  teeTimeIsCancelled: z.boolean().optional().nullable(),
  isCheckInWindowOpen: z.boolean().optional(),
  checkInWindowError: z.string().optional().nullable(),
  starterCheckedInAt: z.string().optional().nullable(),
  createdAt: z.string().optional(),
  memberPricedSeats: z.array(memberPricedSeatSchema).optional().default([]),
}).passthrough());

export const getStarterBookingsResponseSchema = z.object({
  data: z.array(starterBookingSchema).optional(),
  bookings: z.array(starterBookingSchema).optional(),
});

// Cleanup Expired Bookings Response
export const cleanupExpiredBookingsResponseSchema = z.object({
  message: z.string().optional(),
  count: z.number().optional(),
});

// Sync Tee Time Pricing Response
export const syncTeeTimePricingResponseSchema = z.object({
  message: z.string().optional(),
  data: z
    .object({
      updated_by_day: z.record(z.string(), z.number()).optional(),
      total_updated: z.number().optional(),
    })
    .optional(),
});

export const WEEKDAY_KEYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;

// POST /tee_times/bulk-pricing/ -- reprice existing tee times by date + time
// range. Optional change fields left undefined are not touched.
export const bulkTeeTimePricingRequestSchema = z
  .object({
    start_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    end_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    start_time: z.string().regex(/^\d{2}:\d{2}$/),
    end_time: z.string().regex(/^\d{2}:\d{2}$/),
    weekdays: z.array(z.enum(WEEKDAY_KEYS)).optional(),
    member_price: z.number().nonnegative().optional(),
    non_member_price: z.number().nonnegative().optional(),
    women_only: z.boolean().optional(),
    band_label: z.string().max(60).nullable().optional(),
    dry_run: z.boolean().default(false),
  })
  .refine(
    (v) =>
      v.member_price !== undefined ||
      v.non_member_price !== undefined ||
      v.women_only !== undefined ||
      v.band_label !== undefined,
    { message: "Change at least one of the prices, women-only or label" },
  );

const bulkTeeTimePricingResultSchema = z.preprocess(
  camelizeKeys,
  z.object({
    matched: z.coerce.number().default(0),
    updated: z.coerce.number().default(0),
    withBookings: z.coerce.number().default(0),
    dryRun: z.boolean().optional(),
  }),
);

// Envelope is {data: {...}}; tolerate the counts at the top level too.
export const bulkTeeTimePricingResponseSchema = z.preprocess((raw) => {
  if (raw && typeof raw === "object" && !Array.isArray(raw)) {
    const data = (raw as { data?: unknown }).data;
    if (data && typeof data === "object") return data;
  }
  return raw;
}, bulkTeeTimePricingResultSchema);

// Export types
export type GenerateTeeTimesRequest = z.infer<typeof generateTeeTimesRequestSchema>;
export type TeeTimeRequest = z.infer<typeof teeTimeRequestSchema>;
export type TeeTime = z.infer<typeof teeTimeSchema>;
export type GetTeeTimesParams = z.infer<typeof getTeeTimesParamsSchema>;
export type GetTeeTimesResponse = z.infer<typeof getTeeTimesResponseSchema>;
export type GetTeeTimeResponse = z.infer<typeof getTeeTimeResponseSchema>;
export type GenerateTeeTimesResponse = z.infer<typeof generateTeeTimesResponseSchema>;
export type TeeTimeBooking = z.infer<typeof teeTimeBookingSchema>;
export type GetBookingsParams = z.infer<typeof getBookingsParamsSchema>;
export type GetBookingsResponse = z.infer<typeof getBookingsResponseSchema>;
export type GetBookingResponse = z.infer<typeof getBookingResponseSchema>;
export type CancelBookingRequest = z.infer<typeof cancelBookingRequestSchema>;
export type CancelBookingResponse = z.infer<typeof cancelBookingResponseSchema>;
export type CancelBookingResult = z.infer<typeof cancelBookingResultSchema>;
export type ClosureSummary = z.infer<typeof closureSummarySchema>;
export type ApplyClosureRequest = z.infer<typeof applyClosureRequestSchema>;
export type ApplyClosureResponse = z.infer<typeof applyClosureResponseSchema>;
export type CleanupExpiredBookingsResponse = z.infer<typeof cleanupExpiredBookingsResponseSchema>;
export type BulkTeeTimePricingRequest = z.input<typeof bulkTeeTimePricingRequestSchema>;
export type BulkTeeTimePricingResult = z.infer<typeof bulkTeeTimePricingResponseSchema>;
export type WeekdayKey = (typeof WEEKDAY_KEYS)[number];
export type SyncTeeTimePricingResponse = z.infer<typeof syncTeeTimePricingResponseSchema>;
export type StarterBookingRequest = z.infer<typeof starterBookingRequestSchema>;
export type StarterBookingResponse = z.infer<typeof starterBookingResponseSchema>;
export type StarterCheckInRequest = z.infer<typeof starterCheckInRequestSchema>;
export type StarterCheckInResponse = z.infer<typeof starterCheckInResponseSchema>;
export type GetStarterBookingsParams = z.infer<typeof getStarterBookingsParamsSchema>;
export type StarterBooking = z.infer<typeof starterBookingSchema>;
export type GetStarterBookingsResponse = z.infer<typeof getStarterBookingsResponseSchema>;

