import { z } from 'zod';

import { toCamelCaseDeep } from '@/lib/case';

const membershipPlanRawSchema = z.object({
  id: z.guid().optional(),
  name: z.string().optional().nullable(),
  plan_name: z.string().optional().nullable(),
  planName: z.string().optional().nullable(),
  membership_type: z.string().optional().nullable(),
  membershipType: z.string().optional().nullable(),
  duration_months: z.number().optional().nullable(),
  durationMonths: z.number().optional().nullable(),
  description: z.string().optional().nullable(),
  base_price: z.number().optional().nullable(),
  basePrice: z.number().optional().nullable(),
  discount_percentage: z.number().optional().nullable(),
  discountPercentage: z.number().optional().nullable(),
  final_price: z.number().optional().nullable(),
  finalPrice: z.number().optional().nullable(),
  benefits: z.record(z.string(), z.unknown()).optional().nullable(),
  restrictions: z.record(z.string(), z.unknown()).optional().nullable(),
});

const membershipRawSchema = z.object({
  id: z.guid().optional(),
  membership_number: z.string().optional().nullable(),
  membershipNumber: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  start_date: z.string().optional().nullable(),
  startDate: z.string().optional().nullable(),
  end_date: z.string().optional().nullable(),
  endDate: z.string().optional().nullable(),
  renewal_date: z.string().optional().nullable(),
  renewalDate: z.string().optional().nullable(),
  auto_renewal: z.boolean().optional().nullable(),
  autoRenewal: z.boolean().optional().nullable(),
  joined_date: z.string().optional().nullable(),
  joinedDate: z.string().optional().nullable(),
  plan: membershipPlanRawSchema.optional().nullable(),
});

const accountRawSchema = z.object({
  // PostgreSQL also accepts legacy UUIDs with nonstandard variant bits.
  id: z.guid(),
  title: z.string().optional().nullable(),
  first_name: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  middle_name: z.string().optional().nullable(),
  middleName: z.string().optional().nullable(),
  last_name: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  phone_number: z.string().optional().nullable(),
  phoneNumber: z.string().optional().nullable(),
  email: z.union([z.string().email(), z.null()]).optional(),
  username: z.string().optional().nullable(),
  gender: z.string().optional().nullable(),
  date_of_birth: z.string().optional().nullable(),
  dateOfBirth: z.string().optional().nullable(),
  profile_image_url: z.string().url().optional().nullable(),
  profileImageUrl: z.string().url().optional().nullable(),
  profileImage: z.string().url().optional().nullable(),
  account_type: z.string().optional().nullable(),
  accountType: z.string().optional().nullable(),
  address: z.string().optional().nullable(),
  is_active: z.boolean().optional(),
  isActive: z.boolean().optional(),
  is_verified: z.boolean().optional(),
  isVerified: z.boolean().optional(),
  is_member: z.boolean().optional(),
  isMember: z.boolean().optional(),
  membership_number: z.string().optional().nullable(),
  membershipNumber: z.string().optional().nullable(),
  booking_rate: z.object({ tier: z.string(), price: z.number().nullable().optional() }).optional().nullable(),
  bookingRate: z.object({ tier: z.string(), price: z.number().nullable().optional() }).optional().nullable(),
  repository_locked: z.boolean().optional().nullable(),
  repositoryLocked: z.boolean().optional().nullable(),
  created_at: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updated_at: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  handicap: z.number().optional().nullable(),
  club_id: z.guid().optional().nullable(),
  clubId: z.guid().optional().nullable(),
  clubName: z.string().optional().nullable(),
  totalRounds: z.number().optional().nullable(),
  totalConnections: z.number().optional().nullable(),
  membership: membershipRawSchema.optional().nullable(),
});

const normalizeMembershipPlan = (plan?: z.infer<typeof membershipPlanRawSchema>) => {
  if (!plan) return undefined;
  return {
    id: plan.id ?? null,
    membershipType: plan.membershipType ?? plan.membership_type ?? null,
    planName: plan.planName ?? plan.plan_name ?? plan.name ?? null,
    durationMonths: plan.durationMonths ?? plan.duration_months ?? null,
    description: plan.description ?? null,
    basePrice: plan.basePrice ?? plan.base_price ?? null,
    discountPercentage: plan.discountPercentage ?? plan.discount_percentage ?? null,
    finalPrice: plan.finalPrice ?? plan.final_price ?? plan.basePrice ?? plan.base_price ?? null,
    benefits: plan.benefits ?? undefined,
    restrictions: plan.restrictions ?? undefined,
  };
};

const normalizeMembership = (membership?: z.infer<typeof membershipRawSchema>) => {
  if (!membership) return undefined;

  return {
    id: membership.id ?? null,
    membershipNumber: membership.membershipNumber ?? membership.membership_number ?? null,
    status: membership.status ?? null,
    startDate: membership.startDate ?? membership.start_date ?? null,
    endDate: membership.endDate ?? membership.end_date ?? null,
    renewalDate: membership.renewalDate ?? membership.renewal_date ?? null,
    autoRenewal: membership.autoRenewal ?? membership.auto_renewal ?? false,
    joinedDate: membership.joinedDate ?? membership.joined_date ?? null,
    plan: normalizeMembershipPlan(membership.plan ?? undefined),
  };
};

// Account Schema
export const accountSchema = accountRawSchema.transform((data) => ({
  id: data.id,
  title: data.title ?? null,
  firstName: data.firstName ?? data.first_name ?? null,
  middleName: data.middleName ?? data.middle_name ?? null,
  lastName: data.lastName ?? data.last_name ?? null,
  phoneNumber: data.phoneNumber ?? data.phone_number ?? null,
  email: data.email ?? null,
  username: data.username ?? null,
  gender: data.gender ?? null,
  dateOfBirth: data.dateOfBirth ?? data.date_of_birth ?? null,
  profileImageUrl: data.profileImageUrl ?? data.profile_image_url ?? data.profileImage ?? null,
  accountType: data.accountType ?? data.account_type ?? null,
  address: data.address ?? null,
  isActive: data.isActive ?? data.is_active ?? null,
  isVerified: data.isVerified ?? data.is_verified ?? null,
  isMember: data.isMember ?? data.is_member ?? null,
  membershipNumber: data.membershipNumber ?? data.membership_number ?? null,
  bookingRate: data.bookingRate ?? data.booking_rate ?? null,
  repositoryLocked: data.repositoryLocked ?? data.repository_locked ?? null,
  createdAt: data.createdAt ?? data.created_at ?? null,
  updatedAt: data.updatedAt ?? data.updated_at ?? null,
  handicap: data.handicap ?? null,
  clubId: data.clubId ?? data.club_id ?? null,
  clubName: data.clubName ?? null,
  totalRounds: data.totalRounds ?? null,
  totalConnections: data.totalConnections ?? null,
  membership: normalizeMembership(data.membership ?? undefined),
}));

// Get Accounts Response
export const getAccountsParamsSchema = z.object({
  search: z.string().optional(),
  accountType: z.string().optional(),
  /** Omitted = active only. */
  isActive: z.union([z.boolean(), z.literal("all")]).optional(),
  /** Has a membership (and so a Membership ID). */
  member: z.enum(["yes", "no"]).optional(),
  isVerified: z.enum(["yes", "no"]).optional(),
  /** Has set a password (signed up or activated). */
  hasLogin: z.enum(["yes", "no"]).optional(),
  sortBy: z.enum(["created_at", "updated_at", "name", "email", "account_type", "handicap", "membership_number"]).optional(),
  sortDir: z.enum(["asc", "desc"]).optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
});

const paginationMetaSchema = z.object({
  page: z.number().optional(),
  pageSize: z.number().optional(),
  page_size: z.number().optional(),
  total: z.number().optional(),
  totalPages: z.number().optional(),
  total_pages: z.number().optional(),
}).optional();

export const getAccountsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.array(accountSchema).optional(),
  accounts: z.array(accountSchema).optional(),
  meta: paginationMetaSchema,
  // Fallback fields for backward compatibility
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
});

// Account types assignable from the admin UI. The backend column is a free-form
// varchar, but only these values are meaningful/known application roles.
export const assignableAccountTypeSchema = z.enum(['admin', 'staff', 'starter', 'marshal', 'golfer']);
export type AssignableAccountType = z.infer<typeof assignableAccountTypeSchema>;

// Update Account Request
export const updateAccountRequestSchema = z.object({
  firstName: z.string().optional(),
  lastName: z.string().optional(),
  middleName: z.string().optional(),
  phoneNumber: z.string().optional(),
  phone_number: z.string().optional(),
  username: z.string().optional(),
  email: z.string().email().optional(),
  handicap: z.string().optional(),
  club_id: z.string().uuid().optional(),
  accountType: assignableAccountTypeSchema.optional(),
  isActive: z.boolean().optional(),
}).partial();

// Update Account Response
export const updateAccountResponseSchema = z.object({
  data: accountSchema.optional(),
});

// Create Account Request (admin only)
export const createAccountRequestSchema = z.object({
  firstName: z.string().min(1),
  lastName: z.string().min(1),
  email: z.string().email().optional(),
  phoneNumber: z.string().optional(),
  accountType: assignableAccountTypeSchema,
  password: z.string().min(8).optional(),
  /** Console role (admins only); omitted = the account type's built-in role. */
  roleId: z.string().uuid().optional(),
});

// Create Account Response
export const createAccountResponseSchema = z.object({
  data: z.object({
    account: accountSchema.optional(),
    created_golfer_profile: z.boolean().optional(),
  }).optional(),
});

// Get Account Profile Response
export const getAccountProfileResponseSchema = z.object({
  data: accountSchema.optional(),
});

// Account Statistics Schema
export const accountStatsSchema = z.object({
  totalRounds: z.number().optional(),
  totalBookings: z.number().optional(),
  averageScore: z.number().optional().nullable(),
  bestScore: z.number().optional().nullable(),
  handicap: z.number().optional().nullable(),
});

// Get Account Stats Response
export const getAccountStatsResponseSchema = z.object({
  data: accountStatsSchema.optional(),
});

// Connection Schema
// GET /accounts/connections/ sends snake_case and no account id.
export const connectionSchema = z.preprocess(toCamelCaseDeep, z.object({
  id: z.string().uuid(),
  accountId: z.string().uuid().optional(),
  friendId: z.string().uuid(),
  status: z.enum(['pending', 'accepted', 'declined']).optional(),
  createdAt: z.string().optional(),
}).passthrough());

export const connectionRequestSchema = z.object({
  id: z.string().uuid(),
  requesterId: z.string().uuid().optional(),
  requesteeId: z.string().uuid().optional(),
  friendId: z.string().uuid().optional(),
  status: z.string().optional(),
  createdAt: z.string().optional().nullable(),
});

export const roundInviteSchema = z.object({
  id: z.string(),
  roundId: z.string().optional().nullable(),
  roundName: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  invitedBy: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
});

export const equipmentSchema = z.object({
  id: z.string().uuid(),
  name: z.string().optional().nullable(),
  type: z.string().optional().nullable(),
  brand: z.string().optional().nullable(),
  model: z.string().optional().nullable(),
  specs: z.record(z.string(), z.unknown()).optional().nullable(),
  status: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
});

export const galleryItemSchema = z.object({
  id: z.string().uuid().optional(),
  url: z.string().optional(),
  thumbnailUrl: z.string().optional().nullable(),
  caption: z.string().optional().nullable(),
  altText: z.string().optional().nullable(),
  isPublic: z.boolean().optional().nullable(),
  createdAt: z.string().optional().nullable(),
});

export const setGalleryImageRequestSchema = z.object({
  mediaId: z.string().uuid(),
});

export const connectionRequestPayloadSchema = z.object({
  friendId: z.string().uuid(),
});

export const getConnectionRequestsResponseSchema = z.object({
  data: z.array(connectionRequestSchema).optional(),
  requests: z.array(connectionRequestSchema).optional(),
});

export const getRoundInvitesResponseSchema = z.object({
  data: z.array(roundInviteSchema).optional(),
  invites: z.array(roundInviteSchema).optional(),
});

export const getAccountEquipmentsResponseSchema = z.object({
  data: z.array(equipmentSchema).optional(),
  equipments: z.array(equipmentSchema).optional(),
});

export const getAccountGalleryResponseSchema = z.object({
  data: z.array(galleryItemSchema).optional(),
  gallery: z.array(galleryItemSchema).optional(),
});

export const simpleMessageResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z.any().optional(),
});

// Get Account Connections Response
export const getAccountConnectionsResponseSchema = z.object({
  data: z.array(connectionSchema).optional(),
  connections: z.array(connectionSchema).optional(),
});

// Round Schema (simplified)
export const roundSchema = z.object({
  id: z.string().uuid(),
  name: z.string().optional(),
  type: z.enum(['regular', 'tournament']).optional(),
  startDate: z.string().optional(),
  isComplete: z.boolean().optional(),
});

// Get Account Rounds Response
export const getAccountRoundsResponseSchema = z.object({
  data: z.array(roundSchema).optional(),
  rounds: z.array(roundSchema).optional(),
});

// Booking Schema (simplified)
export const bookingSchema = z.object({
  id: z.string().uuid(),
  account_id: z.string().uuid().optional(),
  tee_time_id: z.string().uuid().optional(),
  players_count: z.number().optional(),
  status: z.string().optional(),
  booking_status: z.string().optional().nullable(),
  booking_reference: z.string().optional().nullable(),
  tee_date: z.string().optional().nullable(),
  tee_time: z.string().optional().nullable(),
  total_price: z.union([z.number(), z.string()]).optional().nullable(),
  created_at: z.string().optional().nullable(),
  createdAt: z.string().optional(),
});

// Get Account Bookings Response
export const getAccountBookingsResponseSchema = z.object({
  data: z.array(bookingSchema).optional(),
  bookings: z.array(bookingSchema).optional(),
});

// Membership Schema (simplified)
export const membershipSchema = z.object({
  id: z.string().uuid(),
  account_id: z.string().uuid().optional(),
  membership_plan_id: z.string().uuid().optional(),
  status: z.string().optional(),
  /** "Active", "Upcoming (2027)" or "Expired (2025)" for a year that is over. */
  display_status: z.string().optional().nullable(),
  start_date: z.string().optional().nullable(),
  end_date: z.string().optional().nullable(),
  plan: z.object({ plan_name: z.string().optional().nullable() }).passthrough().optional().nullable(),
  startDate: z.string().optional(),
  endDate: z.string().optional(),
});

// Get Account Memberships Response
export const getAccountMembershipsResponseSchema = z.object({
  data: z.array(membershipSchema).optional(),
  memberships: z.array(membershipSchema).optional(),
});

// Export types
export type Account = z.infer<typeof accountSchema>;
export type GetAccountsParams = z.infer<typeof getAccountsParamsSchema>;
export type GetAccountsResponse = z.infer<typeof getAccountsResponseSchema>;
export type UpdateAccountRequest = z.infer<typeof updateAccountRequestSchema>;
export type UpdateAccountResponse = z.infer<typeof updateAccountResponseSchema>;
export type CreateAccountRequest = z.infer<typeof createAccountRequestSchema>;
export type CreateAccountResponse = z.infer<typeof createAccountResponseSchema>;
export type GetAccountProfileResponse = z.infer<typeof getAccountProfileResponseSchema>;
export type AccountStats = z.infer<typeof accountStatsSchema>;
export type GetAccountStatsResponse = z.infer<typeof getAccountStatsResponseSchema>;
export type Connection = z.infer<typeof connectionSchema>;
export type GetAccountConnectionsResponse = z.infer<typeof getAccountConnectionsResponseSchema>;
export type Round = z.infer<typeof roundSchema>;
export type GetAccountRoundsResponse = z.infer<typeof getAccountRoundsResponseSchema>;
export type Booking = z.infer<typeof bookingSchema>;
export type GetAccountBookingsResponse = z.infer<typeof getAccountBookingsResponseSchema>;
export type Membership = z.infer<typeof membershipSchema>;
export type GetAccountMembershipsResponse = z.infer<typeof getAccountMembershipsResponseSchema>;
export type ConnectionRequest = z.infer<typeof connectionRequestSchema>;
export type GetConnectionRequestsResponse = z.infer<typeof getConnectionRequestsResponseSchema>;
export type RoundInvite = z.infer<typeof roundInviteSchema>;
export type GetRoundInvitesResponse = z.infer<typeof getRoundInvitesResponseSchema>;
export type Equipment = z.infer<typeof equipmentSchema>;
export type GetAccountEquipmentsResponse = z.infer<typeof getAccountEquipmentsResponseSchema>;
export type GalleryItem = z.infer<typeof galleryItemSchema>;
export type GetAccountGalleryResponse = z.infer<typeof getAccountGalleryResponseSchema>;
export type SimpleMessageResponse = z.infer<typeof simpleMessageResponseSchema>;
