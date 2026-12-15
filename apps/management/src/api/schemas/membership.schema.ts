import { z } from 'zod';

const benefitsSchema = z.record(z.string(), z.any()).optional().nullable();
const restrictionsSchema = z.record(z.string(), z.any()).optional().nullable();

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

const membershipPlanRawSchema = z.object({
  id: z.string().uuid(),
  membership_type: z.string().optional(),
  membershipType: z.string().optional(),
  plan_name: z.string().optional(),
  planName: z.string().optional(),
  duration_months: z.number().int().positive().optional().nullable(),
  durationMonths: z.number().int().positive().optional().nullable(),
  description: z.string().optional().nullable(),
  base_price: z.number().nonnegative().optional(),
  basePrice: z.number().nonnegative().optional(),
  recurring_fee: z.number().nonnegative().optional().nullable(),
  recurringFee: z.number().nonnegative().optional().nullable(),
  discount_percentage: z.number().min(0).max(100).optional().nullable(),
  discountPercentage: z.number().min(0).max(100).optional().nullable(),
  final_price: z.number().nonnegative().optional().nullable(),
  finalPrice: z.number().nonnegative().optional().nullable(),
  benefits: benefitsSchema,
  restrictions: restrictionsSchema,
  is_active: z.boolean().optional(),
  isActive: z.boolean().optional(),
  created_at: z.string().optional(),
  createdAt: z.string().optional(),
  updated_at: z.string().optional(),
  updatedAt: z.string().optional(),
});

// Membership Plan Schema (normalized to camelCase)
export const membershipPlanSchema = membershipPlanRawSchema.transform((data) => {
  const basePrice = data.basePrice ?? data.base_price ?? 0;
  const finalPrice = data.finalPrice ?? data.final_price ?? basePrice;

  return {
    id: data.id,
    membershipType: data.membershipType ?? data.membership_type,
    planName: data.planName ?? data.plan_name ?? '',
    durationMonths: data.durationMonths ?? data.duration_months,
    description: data.description ?? null,
    basePrice,
    /** Yearly subscription; the one-time joining fee is `finalPrice`. */
    recurringFee: data.recurringFee ?? data.recurring_fee ?? null,
    discountPercentage: data.discountPercentage ?? data.discount_percentage,
    finalPrice,
    benefits: data.benefits ?? undefined,
    restrictions: data.restrictions ?? undefined,
    isActive: data.isActive ?? data.is_active ?? false,
    createdAt: data.createdAt ?? data.created_at,
    updatedAt: data.updatedAt ?? data.updated_at,
  };
});

// Get Membership Plans Query Params
export const getMembershipPlansParamsSchema = z.object({
  isActive: z.boolean().optional(),
});

// Get Membership Plans Response
export const getMembershipPlansResponseSchema = z.object({
  data: z.array(membershipPlanSchema).optional(),
  membership_plans: z.array(membershipPlanSchema).optional(),
  meta: paginationMetaSchema,
});

// Create Membership Plan Request
export const createMembershipPlanRequestSchema = z.object({
  membershipType: z.string().min(1),
  planName: z.string().min(1),
  durationMonths: z.number().int().positive(),
  description: z.string().optional().nullable(),
  basePrice: z.number().nonnegative(),
  recurringFee: z.number().nonnegative().optional(),
  discountPercentage: z.number().min(0).max(100).optional(),
  benefits: benefitsSchema,
  restrictions: restrictionsSchema,
  isActive: z.boolean().optional(),
});

// Edit a plan's fees: the one-time joining fee and the yearly subscription.
// `recurringFee: null` removes the plan's annual subscription.
export const updateMembershipPlanFeesRequestSchema = z.object({
  basePrice: z.number().nonnegative().optional(),
  recurringFee: z.number().nonnegative().nullable().optional(),
});
export type UpdateMembershipPlanFeesRequest = z.infer<typeof updateMembershipPlanFeesRequestSchema>;

// Create Membership Plan Response
export const createMembershipPlanResponseSchema = z.object({
  data: membershipPlanSchema.optional(),
});

// Upload Membership Form Response
export const uploadMembershipFormResponseSchema = z.object({
  message: z.string().optional(),
  data: z
    .object({
      url: z.string().url().optional(),
      fileId: z.string().optional(),
    })
    .optional(),
});

// Import Member Schema
export const importMemberSchema = z
  .object({
    membershipPlanId: z.string().uuid(),
    firstName: z.string(),
    lastName: z.string(),
    middleName: z.string().optional().nullable(),
    title: z.string().optional(),
    email: z.string().email().optional().nullable(),
  })
  .catchall(z.any());

// Import Memberships Request (JSON)
export const importMembershipsRequestSchema = z.object({
  members: z.array(importMemberSchema),
});

// Import Memberships Response
const importMembershipErrorSchema = z.object({
  row: z.number().optional(),
  error: z.string().optional(),
  data: z.record(z.string(), z.unknown()).optional(),
});

export const importMembershipsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      total: z.number().optional(),
      createdAccounts: z.number().optional(),
      updatedAccounts: z.number().optional(),
      createdMemberships: z.number().optional(),
      updatedMemberships: z.number().optional(),
      imported: z.number().optional(),
      failed: z.number().optional(),
      errors: z.array(importMembershipErrorSchema).optional(),
    })
    .optional(),
});

const membershipAccountRawSchema = z.object({
  // Membership account id in lists; search rows for golfers without a membership send null, so fall back to the account id.
  id: z.guid().nullable().optional(),
  account_id: z.guid().optional(),
  accountId: z.guid().optional(),
  membership_plan_id: z.guid().optional(),
  planId: z.guid().optional(),
  membership_number: z.string().optional().nullable(),
  membershipNumber: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  start_date: z.string().optional(),
  startDate: z.string().optional(),
  end_date: z.string().optional(),
  endDate: z.string().optional(),
  renewal_date: z.string().optional().nullable(),
  renewalDate: z.string().optional().nullable(),
  auto_renewal: z.boolean().optional(),
  autoRenewal: z.boolean().optional(),
  form_url: z.string().url().optional().nullable(),
  paystack_subscription_code: z.string().optional().nullable(),
  paystackSubscriptionCode: z.string().optional().nullable(),
  formUrl: z.string().url().optional().nullable(),
  joined_date: z.string().optional(),
  joinedDate: z.string().optional(),
  created_at: z.string().optional(),
  createdAt: z.string().optional(),
  updated_at: z.string().optional(),
  updatedAt: z.string().optional(),
  title: z.string().optional().nullable(),
  first_name: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  middle_name: z.string().optional().nullable(),
  middleName: z.string().optional().nullable(),
  last_name: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  email: z.string().email().optional().nullable(),
  gender: z.string().optional().nullable(),
  date_of_birth: z.string().optional().nullable(),
  dateOfBirth: z.string().optional().nullable(),
  profile_image_url: z.string().url().optional().nullable(),
  profileImageUrl: z.string().url().optional().nullable(),
  tybNumber: z.string().optional().nullable(),
  tybid: z.string().optional().nullable(),
  tyb_id: z.string().optional().nullable(),
  public_id: z.string().optional().nullable(),
  publicId: z.string().optional().nullable(),
  display_status: z.string().optional().nullable(),
  displayStatus: z.string().optional().nullable(),
  membership_type: z.string().optional(),
  membershipType: z.string().optional(),
  membership_status: z.string().optional(),
  membershipStatus: z.record(z.string(), z.string()).optional(), // Year-based status mapping like { "2025": "paid", "2026": "paid" }
  account_type: z.string().optional(),
  phone_number: z.string().optional().nullable(),
  phoneNumber: z.string().optional().nullable(),
  username: z.string().optional().nullable(),
  is_active: z.boolean().optional(),
  isActive: z.boolean().optional(),
  is_guest: z.boolean().optional(),
  isGuest: z.boolean().optional(),
  is_verified: z.boolean().optional(),
  isVerified: z.boolean().optional(),
  plan_name: z.string().optional(),
  planName: z.string().optional(),
  duration_months: z.number().int().positive().optional().nullable(),
  durationMonths: z.number().int().positive().optional().nullable(),
  description: z.string().optional().nullable(),
  base_price: z.number().nonnegative().optional().nullable(),
  basePrice: z.number().nonnegative().optional().nullable(),
  discount_percentage: z.number().min(0).max(100).optional().nullable(),
  discountPercentage: z.number().min(0).max(100).optional().nullable(),
  final_price: z.number().nonnegative().optional().nullable(),
  finalPrice: z.number().nonnegative().optional().nullable(),
  benefits: benefitsSchema,
  restrictions: restrictionsSchema,
}).passthrough(); // Allow extra fields that might be present in API responses

// Membership Account Schema (normalized to camelCase)
// Search rows for golfers without a membership send null for every membership
// field; treat null as "not set" so one golfer can't fail the whole list.
const withoutNulls = (value: unknown) =>
  value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).filter(([, v]) => v !== null))
    : value;

export const membershipAccountSchema = z.preprocess(withoutNulls, membershipAccountRawSchema).transform((data) => {
  const basePrice = data.basePrice ?? data.base_price;
  const finalPrice = data.finalPrice ?? data.final_price ?? basePrice;

  return {
    id: data.id ?? data.accountId ?? data.account_id ?? "",
    accountId: data.accountId ?? data.account_id,
    planId: data.planId ?? data.membership_plan_id,
    membershipNumber: data.membershipNumber ?? data.membership_number,
    status: data.status ?? data.membership_status ?? 'pending',
    startDate: data.startDate ?? data.start_date ?? null,
    endDate: data.endDate ?? data.end_date ?? null,
    renewalDate: data.renewalDate ?? data.renewal_date ?? null,
    autoRenewal: data.autoRenewal ?? data.auto_renewal ?? false,
    paystackSubscriptionCode: data.paystackSubscriptionCode ?? data.paystack_subscription_code ?? null,
    formUrl: data.formUrl ?? data.form_url ?? null,
    joinedDate: data.joinedDate ?? data.joined_date ?? null,
    createdAt: data.createdAt ?? data.created_at ?? null,
    updatedAt: data.updatedAt ?? data.updated_at ?? null,
    title: data.title ?? null,
    firstName: data.firstName ?? data.first_name ?? null,
    middleName: data.middleName ?? data.middle_name ?? null,
    lastName: data.lastName ?? data.last_name ?? null,
    email: data.email ?? null,
    gender: data.gender ?? null,
    dateOfBirth: data.dateOfBirth ?? data.date_of_birth ?? null,
    profileImageUrl: data.profileImageUrl ?? data.profile_image_url ?? null,
    tybNumber: data.tybNumber ?? data.tybid ?? data.tyb_id ?? null,
    publicId: data.publicId ?? data.public_id ?? null,
    // Current state (active-today rule) or the latest year's label, e.g. "Expired (2025)".
    displayStatus: data.displayStatus ?? data.display_status ?? null,
    membershipType: data.membershipType ?? data.membership_type ?? null,
    membershipStatus: data.membershipStatus ?? undefined, // Year-based status mapping
    phoneNumber: data.phoneNumber ?? data.phone_number ?? null,
    username: data.username ?? null,
    isActive: data.isActive ?? data.is_active ?? true,
    isGuest: data.isGuest ?? data.is_guest ?? false,
    isVerified: data.isVerified ?? data.is_verified ?? false,
    planName: data.planName ?? data.plan_name ?? null,
    durationMonths: data.durationMonths ?? data.duration_months ?? null,
    description: data.description ?? null,
    basePrice,
    discountPercentage: data.discountPercentage ?? data.discount_percentage,
    finalPrice,
    benefits: data.benefits ?? undefined,
    restrictions: data.restrictions ?? undefined,
  };
});

// Get Membership Accounts Query Params
export const getMembershipAccountsParamsSchema = z.object({
  year: z.string().optional(),
  accountId: z.string().uuid().optional(),
  page: z.number().int().positive().optional(),
  page_size: z.number().int().positive().optional(),
  status: z.string().optional(),
  plan_id: z.string().optional(),
  sort_by: z.enum(['name', 'first_name', 'membership_id', 'plan', 'status', 'joined']).optional(),
  sort_dir: z.enum(['asc', 'desc']).optional(),
  query: z.string().optional(),
});

// Get Membership Accounts Response
export const getMembershipAccountsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.union([
    z.array(membershipAccountSchema),
    z.object({
      members: z.array(membershipAccountSchema).optional(),
      membership_accounts: z.array(membershipAccountSchema).optional(),
      meta: paginationMetaSchema.optional(),
    }),
  ]).optional(),
  membership_accounts: z.array(membershipAccountSchema).optional(),
  total: z.number().optional(),
  meta: paginationMetaSchema.optional(),
});

// Get Membership Account Response
export const getMembershipAccountResponseSchema = z.object({
  data: membershipAccountSchema.optional(),
});

export const cancelMembershipRequestSchema = z.object({
  cancellationReason: z.string().optional().nullable(),
});

export const cancelMembershipResponseSchema = z.object({
  message: z.string().optional(),
  data: membershipAccountSchema.optional(),
});

export const deleteMembershipAccountParamsSchema = z.object({
  hardDelete: z.boolean().optional(),
  deleteMemberships: z.boolean().optional(),
});

export const deleteMembershipAccountResponseSchema = z.object({
  message: z.string().optional(),
  data: z.unknown().optional(),
});

export const deleteMembershipPlanParamsSchema = z.object({
  force: z.boolean().optional(),
  hardDelete: z.boolean().optional(),
});

export const deleteMembershipPlanResponseSchema = z.object({
  message: z.string().optional(),
  data: z
    .object({
      planId: z.string().optional(),
      force: z.boolean().optional(),
      hardDeleted: z.boolean().optional(),
      membershipsAffected: z.number().optional(),
    })
    .optional(),
});

const membershipEntrySchema = z.object({
  start_date: z.string().min(1),
  status: z.string().min(1),
});

export const createManualMembershipRequestSchema = z
  .object({
    first_name: z.string().min(1),
    last_name: z.string().min(1),
    middle_name: z.string().optional().nullable(),
    email: z.string().email().optional().nullable(),
    phone_number: z.string().optional().nullable(),
    gender: z.string().optional().nullable(),
    title: z.string().optional().nullable(),
    address: z.string().optional().nullable(),
    date_of_birth: z.string().optional().nullable(),
    profile_image_url: z.string().url().optional().nullable(),
    handicap: z.number().optional().nullable(),
    membership_plan_id: z.string().uuid(),
    memberships: z.array(membershipEntrySchema).min(1),
  })
  .strict();

const createManualMembershipAccountSchema = z.object({
  id: z.string().uuid(),
  title: z.string().optional().nullable(),
  firstName: z.string().optional(),
  middleName: z.string().optional().nullable(),
  lastName: z.string().optional(),
  gender: z.string().optional().nullable(),
  dateOfBirth: z.string().optional().nullable(),
  username: z.string().optional().nullable(),
  accountType: z.string().optional().nullable(),
  isActive: z.boolean().optional(),
  isVerified: z.boolean().optional(),
  isGuest: z.boolean().optional(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  tybid: z.string().optional().nullable(),
});

const createManualMembershipDataSchema = z.object({
  account: createManualMembershipAccountSchema.optional(),
  // Membership record shape varies across endpoints; keep permissive but structured.
  membership: z.unknown().optional(),
  membershipPlan: z.unknown().optional(),
  isNewAccount: z.boolean().optional(),
});

export const createManualMembershipResponseSchema = z.object({
  status_code: z.number().optional(),
  data: createManualMembershipDataSchema.optional(),
  message: z.string().optional(),
});

// Export types
export type MembershipPlan = z.infer<typeof membershipPlanSchema>;
export type GetMembershipPlansParams = z.infer<typeof getMembershipPlansParamsSchema>;
export type GetMembershipPlansResponse = z.infer<typeof getMembershipPlansResponseSchema>;
export type CreateMembershipPlanRequest = z.infer<typeof createMembershipPlanRequestSchema>;
export type CreateMembershipPlanResponse = z.infer<typeof createMembershipPlanResponseSchema>;
export type UploadMembershipFormResponse = z.infer<typeof uploadMembershipFormResponseSchema>;
export type ImportMember = z.infer<typeof importMemberSchema>;
export type ImportMembershipsRequest = z.infer<typeof importMembershipsRequestSchema>;
export type ImportMembershipsResponse = z.infer<typeof importMembershipsResponseSchema>;
export type MembershipAccount = z.infer<typeof membershipAccountSchema>;
export type GetMembershipAccountsParams = z.infer<typeof getMembershipAccountsParamsSchema>;
export type GetMembershipAccountsResponse = z.infer<typeof getMembershipAccountsResponseSchema>;
export type GetMembershipAccountResponse = z.infer<typeof getMembershipAccountResponseSchema>;
export type CancelMembershipRequest = z.infer<typeof cancelMembershipRequestSchema>;
export type CancelMembershipResponse = z.infer<typeof cancelMembershipResponseSchema>;
export type CreateManualMembershipRequest = z.infer<typeof createManualMembershipRequestSchema>;
export type CreateManualMembershipResponse = z.infer<typeof createManualMembershipResponseSchema>;
export type DeleteMembershipAccountParams = z.infer<typeof deleteMembershipAccountParamsSchema>;
export type DeleteMembershipAccountResponse = z.infer<typeof deleteMembershipAccountResponseSchema>;
export type DeleteMembershipPlanParams = z.infer<typeof deleteMembershipPlanParamsSchema>;
export type DeleteMembershipPlanResponse = z.infer<typeof deleteMembershipPlanResponseSchema>;

// Public member repository types
export type PublicMemberAccount = {
  id: string;
  title?: string | null;
  firstName: string;
  middleName?: string | null;
  lastName: string;
  gender?: string | null;
  handicap?: number | null | string;
  dateOfBirth?: string | null;
  profileImageUrl?: string | null;
  email?: string | null;
  username?: string | null;
  publicId?: string | null;
  membershipNumber?: string | null;
  accountType?: string | null;
  address?: unknown;
  isActive?: boolean;
  isVerified?: boolean;
  isGuest?: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
  joinedDate?: string | null;
};

export type PublicStatistics = {
  accountId?: string;
  totalRounds?: number;
  averageScore?: number;
  bestScore?: number;
  worstScore?: number;
  totalCondors?: number;
  totalAlbatrosses?: number;
  totalEagles?: number;
  totalBirdies?: number;
  totalPars?: number;
  totalBogeys?: number;
  totalDoubleBogeys?: number;
  totalTripleBogeys?: number;
  lastUpdated?: string | null;
};

export type PublicPerformance = {
  accountId?: string;
  username?: string;
  firstName?: string;
  lastName?: string;
  handicap?: number | null;
  totalRounds?: number;
  averageScore?: number;
  bestScore?: number;
  worstScore?: number;
  roundsUnderPar?: number;
  roundsPar?: number;
  roundsOverPar?: number;
  underParPercentage?: number | null;
  lastRoundDate?: string | null;
  firstRoundDate?: string | null;
};

export type PublicMembershipEntry = {
  id?: string;
  accountId?: string;
  membershipPlanId?: string;
  membershipNumber?: string | null;
  status?: string | null;
  displayStatus?: string | null;
  periodYear?: number | null;
  isCurrent?: boolean;
  startDate?: string | null;
  endDate?: string | null;
  renewalDate?: string | null;
  autoRenewal?: boolean;
  formUrl?: string | null;
  paymentId?: string | null;
  paystackSubscriptionCode?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
  joinedDate?: string | null;
  plan?: {
    id?: string;
    membershipType?: string;
    planName?: string;
    durationMonths?: number | null;
    description?: string | null;
    basePrice?: number | null;
    discountPercentage?: number | null;
    finalPrice?: number | null;
    benefits?: Record<string, unknown>;
    restrictions?: Record<string, unknown>;
    isActive?: boolean;
  };
};

export type PublicMemberDetail = {
  account: PublicMemberAccount;
  publicId: string;
  displayStatus?: string | null;
  memberships?: PublicMembershipEntry[];
  totalMemberships?: number;
  activeMemberships?: number;
  golfer?: {
    id?: string;
    accountId?: string;
    handicap?: number | null;
    clubId?: string | null;
    clubName?: string | null;
    createdAt?: string | null;
    updatedAt?: string | null;
  };
  statistics?: PublicStatistics;
  performance?: PublicPerformance;
  membershipStatus?: Record<string, string>; // Year -> Status mapping (e.g., { "2022": "paid", "2023": "new" })
  repository?: PublicMemberRepositoryInfo;
};

/** A person a family / corporate membership covers (ID TYB/A189/1). */
export type LinkedMember = {
  publicId: string;
  title?: string | null;
  firstName?: string | null;
  middleName?: string | null;
  lastName?: string | null;
  membershipNumber?: string | null;
  memberRelationship?: string | null;
};

export type PublicMemberRepositoryInfo = {
  /** The member has updated their profile: the repository shows a thank-you instead of their card. */
  profileSubmitted?: boolean;
  planType?: string | null;
  canAddMembers?: boolean;
  /** Set when this person is covered by someone else's membership. */
  mainMember?: Omit<LinkedMember, "memberRelationship"> | null;
  linkedMembers?: LinkedMember[];
  pendingRequests?: { profile?: number; addMember?: number; plan?: number };
};

export type MemberChangeKind = "profile" | "add_member" | "plan" | "join";

/** Fields a member may ask to change (profile) or give for someone they add (add_member). */
export type MemberChangeFields = {
  title?: string;
  firstName?: string;
  middleName?: string;
  lastName?: string;
  dateOfBirth?: string;
  gender?: "male" | "female" | "";
  handicap?: string;
  joinedDate?: string;
  relationship?: string;
  membershipPlanId?: string;
};

export type PublicPlan = { id: string; planName: string; membershipType?: string | null };

export type MemberChangeRequest = {
  id: string;
  kind: MemberChangeKind;
  changes: Record<string, string | number>;
  photoUrl?: string | null;
  contact?: string | null;
  /** The requester's account email / phone, when they have an account. */
  email?: string | null;
  phone?: string | null;
  status: "pending" | "approved" | "rejected";
  reviewNote?: string | null;
  reviewedAt?: string | null;
  reviewedByName?: string | null;
  createdAt: string;
  createdAccountId?: string | null;
  /** Empty for a join request (no account until it's approved). */
  accountId?: string | null;
  requestedPlanName?: string | null;
  currentPlanName?: string | null;
  title?: string | null;
  firstName?: string | null;
  middleName?: string | null;
  lastName?: string | null;
  dateOfBirth?: string | null;
  gender?: string | null;
  joinedDate?: string | null;
  profileImageUrl?: string | null;
  membershipNumber?: string | null;
  handicap?: number | string | null;
};

export type PublicGolferRanking = {
  accountId?: string;
  publicId: string;
  firstName?: string;
  lastName?: string;
  middleName?: string | null;
  email?: string | null;
  profileImageUrl?: string | null;
  handicap?: number | null;
  totalRounds?: number;
  averageScore?: number | null;
  bestScore?: number | null;
  worstScore?: number | null;
  roundsUnderPar?: number;
  roundsPar?: number;
  roundsOverPar?: number;
  underParPercentage?: number | null;
  lastRoundDate?: string | null;
  firstRoundDate?: string | null;
  rank: number;
};

export type PublicGolferCompareEntry = {
  publicId: string;
  account: PublicMemberAccount;
  handicap?: number | null;
  statistics?: PublicStatistics;
  performance?: PublicPerformance;
  rank?: number;
};

export type PublicGolferCompareData = {
  golferA: PublicGolferCompareEntry;
  golferB: PublicGolferCompareEntry;
  headToHead: {
    roundsPlayedTogether?: number;
    winsA?: number;
    winsB?: number;
    ties?: number;
    recentRounds?: Array<{
      roundId: string;
      roundName: string;
      roundDate: string;
      roundType?: string;
      scoreA?: number;
      scoreB?: number;
      winner?: "a" | "b" | "tie";
    }>;
  };
};

export type PublicGolferRankResponse = {
  golfers: PublicGolferRanking[];
  total?: number;
  page?: number;
  pageSize?: number;
  sortBy?: string;
  order?: string;
};

// Generate Members Information Report Params
export const generateMembersReportParamsSchema = z.object({
  format: z.enum(['pdf', 'excel', 'json']).optional().default('json'),
  status: z.enum(['active', 'expired', 'cancelled']).optional(),
  excludeMembers: z.string().optional(), // comma-separated list of tybids
  sortBy: z.enum(['first_name', 'tybid', 'last_name', 'membership_plan']).optional(),
  sortOrder: z.enum(['asc', 'desc']).optional().default('asc'),
  title: z.string().optional(),
  excludeFields: z.string().optional(), // comma-separated list of field names
  useNa: z.boolean().optional().default(false),
  excludeInitials: z.boolean().optional().default(false),
  emptyStatusText: z.string().optional(),
  textAlign: z.enum(['center', 'left', 'right']).optional(),
  // The Memberships page's filters and sort: the file lists exactly what the page shows.
  list_year: z.string().optional(),
  list_status: z.string().optional(),
  list_plan_id: z.string().optional(),
  list_query: z.string().optional(),
  list_sort_by: z.string().optional(),
  list_sort_dir: z.enum(['asc', 'desc']).optional(),
});

export type GenerateMembersReportParams = z.infer<typeof generateMembersReportParamsSchema>;
// Get Public Golfer Ranks Query Params
export const getPublicGolferRanksParamsSchema = z.object({
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
  page_size: z.number().int().positive().optional(), // API accepts both
  sortBy: z.enum(['first_name', 'last_name', 'tybid', 'averageScore', 'totalRounds', 'bestScore', 'handicap', 'lastRoundDate']).optional(),
  orderBy: z.enum(['asc', 'desc', 'ASC', 'DESC']).optional().default('asc'),
  order: z.enum(['asc', 'desc', 'ASC', 'DESC']).optional().default('asc'), // alias for orderBy
});

export type GetPublicGolferRanksParams = z.infer<typeof getPublicGolferRanksParamsSchema>;// Subscribe Membership Request
export const subscribeMembershipRequestSchema = z.object({
  membershipPlanId: z.string().uuid().optional(),
  membership_plan_id: z.string().uuid().optional(), // API accepts both
  accountId: z.string().uuid().optional(),
  status: z.enum(['new', 'paid']).optional(),
  firstName: z.string().min(1).optional(),
  lastName: z.string().min(1).optional(),
  email: z.string().email().optional(),
  phone: z.string().optional(),
  startDate: z.string().optional(),
  autoRenewal: z.boolean().optional().default(false),
  auto_renewal: z.boolean().optional(), // API accepts both
  paymentMethod: z.enum(['paystack', 'manual', 'bank_transfer']).optional(),
  formUrl: z.string().url().optional(),
}).refine(
  (data) => data.membershipPlanId || data.membership_plan_id,
  {
    message: "Either membershipPlanId or membership_plan_id is required",
  }
);

export type SubscribeMembershipRequest = z.infer<typeof subscribeMembershipRequestSchema>;

// Subscribe Membership Response
export const subscribeMembershipResponseSchema = z.object({
  data: membershipAccountSchema.optional(),
  message: z.string().optional(),
  paymentUrl: z.string().url().optional(),
  reference: z.string().optional(),
});

export type SubscribeMembershipResponse = z.infer<typeof subscribeMembershipResponseSchema>;

// Confirm Membership Payment Request
export const confirmMembershipPaymentRequestSchema = z.object({
  reference: z.string().min(1),
  membershipId: z.string().uuid().optional(),
});

export type ConfirmMembershipPaymentRequest = z.infer<typeof confirmMembershipPaymentRequestSchema>;

// Confirm Membership Payment Response
export const confirmMembershipPaymentResponseSchema = z.object({
  data: membershipAccountSchema.optional(),
  message: z.string().optional(),
  status: z.enum(['success', 'failed', 'pending']).optional(),
});

export type ConfirmMembershipPaymentResponse = z.infer<typeof confirmMembershipPaymentResponseSchema>;

// Search Members Query Params
export const searchMembersParamsSchema = z.object({
  query: z.string().min(1),
  page: z.number().int().positive().optional(),
  page_size: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(), // API accepts both
  status: z.enum(['new', 'paid']).optional(),
  membershipType: z.string().optional(),
});

export type SearchMembersParams = z.infer<typeof searchMembersParamsSchema>;

// Search Members Response
export const searchMembersResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.union([
    // Nested structure: { data: { members: [...], meta: {...} } }
    z.object({
      members: z.array(membershipAccountSchema).optional(),
      membership_accounts: z.array(membershipAccountSchema).optional(),
      meta: paginationMetaSchema.optional(),
    }),
    // Direct array: { data: [...] }
    z.array(membershipAccountSchema),
  ]).optional(),
  // Also support flat structure without nested data
  members: z.array(membershipAccountSchema).optional(),
  membership_accounts: z.array(membershipAccountSchema).optional(),
  total: z.number().optional(),
  meta: paginationMetaSchema.optional(),
});

export type SearchMembersResponse = z.infer<typeof searchMembersResponseSchema>;

// Update Public Member Request
export const updatePublicMemberRequestSchema = z.object({
  tybId: z.string().min(1),
  firstName: z.string().min(1),
  middleName: z.string().optional().nullable(),
  lastName: z.string().min(1),
  title: z.string().optional().nullable(),
  email: z.union([z.string().email(), z.literal("")]).optional().nullable(),
  phoneNumber: z.string().optional().nullable(),
  handicap: z.string().optional().nullable(),
});

export type UpdatePublicMemberRequest = z.infer<typeof updatePublicMemberRequestSchema>;

// Update Public Member Response
export const updatePublicMemberResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.object({
    account: z.any().optional(), // Account data structure
    tybid: z.string().optional(),
  }).optional(),
});

export type UpdatePublicMemberResponse = z.infer<typeof updatePublicMemberResponseSchema>;

// Update Membership Account Request
export const updateMembershipAccountRequestSchema = z.object({
  status: z.enum(["active", "new", "paid", "expired", "cancelled", "suspended", "pending", "outstanding", "unpaid", "rejected", "incomplete"]).optional(),
  membership_plan_id: z.string().uuid().optional(),
  auto_renewal: z.boolean().optional(),
  form_url: z.string().url().optional().nullable(),
  paystack_subscription_code: z.string().optional().nullable(),
  account: z.object({
    first_name: z.string().optional(),
    last_name: z.string().optional(),
    middle_name: z.string().optional().nullable(),
    email: z.string().email().optional().nullable(),
    phone_number: z.string().optional().nullable(),
    gender: z.string().optional(),
    title: z.string().optional().nullable(),
    address: z.string().optional().nullable(),
    date_of_birth: z.string().optional().nullable(),
    profile_image_url: z.string().url().optional().nullable(),
    is_active: z.boolean().optional(),
    is_verified: z.boolean().optional(),
  }).optional(),
}).passthrough();

export type UpdateMembershipAccountRequest = z.infer<typeof updateMembershipAccountRequestSchema>;

// Update Membership Account Response
export const updateMembershipAccountResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.union([
    membershipAccountSchema,
    z.array(membershipAccountSchema),
  ]).optional(),
});

export type UpdateMembershipAccountResponse = z.infer<typeof updateMembershipAccountResponseSchema>;

// Delete Membership History Request
export const deleteMembershipHistoryRequestSchema = z.object({
  years: z.array(z.number().int().positive()).min(1, "At least one year is required"),
});

export type DeleteMembershipHistoryRequest = z.infer<typeof deleteMembershipHistoryRequestSchema>;

// Delete Membership History Response
export const deleteMembershipHistoryResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.object({
    deletedYears: z.array(z.number()).optional(),
    deletedCount: z.number().optional(),
  }).optional(),
});

export type DeleteMembershipHistoryResponse = z.infer<typeof deleteMembershipHistoryResponseSchema>;
