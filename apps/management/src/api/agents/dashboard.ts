import { apiClient } from "../client";

export type DashboardOverviewMetrics = {
  golferAccounts?: number;
  appUsers?: number;
  teeTimeRevenueMonthByTeeDate?: number;
  confirmedTeeTimeBookingsMonth?: number;
  paystackRevenueThisYear?: number;
  manualRevenueThisYear?: number;
  walletSpendThisYear?: number;
  paystackRevenueTotal?: number;
  manualRevenueTotal?: number;
  walletSpendTotal?: number;
  pendingRevenue?: number;
  totalAccounts?: number;
  activeAccounts?: number;
  verifiedAccounts?: number;
  totalGolfers?: number;
  totalMembershipPlans?: number;
  activeMembershipPlans?: number;
  totalMemberships?: number;
  activeMemberships?: number;
  pendingMemberships?: number;
  cancelledMemberships?: number;
  totalPayments?: number;
  successfulPayments?: number;
  pendingPayments?: number;
  failedPayments?: number;
  totalPaymentAmount?: number;
  membershipRevenue?: number;
  totalTeeTimeBookings?: number;
  confirmedTeeTimeBookings?: number;
  cancelledTeeTimeBookings?: number;
  pendingTeeTimeBookings?: number;
  teeTimeRevenue?: number;
  totalRounds?: number;
  completedRounds?: number;
  totalPracticeSessions?: number;
  totalTournaments?: number;
  activeTournaments?: number;
  totalTournamentRegistrations?: number;
  confirmedTournamentRegistrations?: number;
  totalNotifications?: number;
  unreadNotifications?: number;
  totalMessages?: number;
  activeSessions?: number;
  totalWalletBalance?: number;
  fundedWallets?: number;
  walletTopupsToday?: number;
  walletTopupsThisWeek?: number;
  walletSpendThisWeek?: number;
};

export type DashboardMembershipSummary = {
  membershipPlanId: string;
  planName: string;
  membershipType: string;
  durationMonths: number;
  basePrice: number;
  finalPrice: number;
  discountPercentage: number;
  benefits: Record<string, unknown>;
  totalMembers: number;
  activeMembers: number;
  pendingMembers: number;
  cancelledMembers: number;
  expiredMembers: number;
  totalRevenue: number;
  firstStartDate: string | null;
  lastEndDate: string | null;
};

export type DashboardPaymentSummary = {
  paymentDate: string;
  totalPayments: number;
  successfulPayments: number;
  pendingPayments: number;
  failedPayments: number;
  refundedPayments: number;
  totalSuccessAmount: number;
  grossAmount: number;
  paystackAmount: number;
  manualAmount: number;
  walletSpendAmount: number;
};

export type DashboardRevenueSummary = {
  revenueMonth: string;
  revenue_month?: string;
  totalBookings: number;
  total_bookings?: number;
  totalRevenue: number;
  total_revenue?: number;
  averageBookingValue: number;
  average_booking_value?: number;
  uniqueCustomers: number;
  unique_customers?: number;
  totalPlayers: number;
  total_players?: number;
  averageGroupSize: number;
  average_group_size?: number;
};

export type DashboardTeeTimeUtilization = {
  teeDate: string;
  teeHour: number;
  totalTeeTimes: number;
  bookedTeeTimes: number;
  utilizationPercentage: number;
  averagePrice: number | null;
  totalRevenue: number | null;
  averageGroupSize: number | null;
};

export type DashboardPlayerPerformance = {
  accountId: string;
  username: string;
  firstName: string;
  lastName: string;
  handicap: number | null;
  totalRounds: number;
  averageScore: number | null;
  bestScore: number | null;
  worstScore: number | null;
  roundsUnderPar: number;
  roundsPar: number;
  roundsOverPar: number;
  underParPercentage: number | null;
  lastRoundDate: string | null;
  firstRoundDate: string | null;
};

export type DashboardHandicapProgression = {
  accountId: string;
  username: string;
  firstName: string;
  lastName: string;
  roundDate: string;
  strokes: number;
  parTotal: number;
  scoreToPar: number;
  currentHandicap: number | null;
  previousScore: number | null;
  scoreChange: number | null;
};

export type DashboardTournamentSummary = {
  tournamentId: string;
  tournamentName: string;
  format: string;
  status: string;
  startDate: string;
  endDate: string;
  numberOfRounds: number;
  isActive: boolean;
  scheduledRounds: number;
  completedRounds: number;
  remainingRounds: number;
  firstRoundDate: string | null;
  lastRoundDate: string | null;
  totalRegistrations: number;
  confirmedRegistrations: number;
  pendingRegistrations: number;
  cancelledRegistrations: number;
  totalTeams: number;
  recordedResults: number;
};

export type DashboardRoundSummary = {
  roundId: string;
  roundName: string;
  roundType: string;
  startDate: string;
  startTime: string | null;
  endDate: string | null;
  holeType: string;
  holeCount: number;
  isComplete: boolean;
  createdBy: string;
  participantCount: number;
  activeParticipants: number;
  completedParticipants: number;
  invitedParticipants: number;
  totalParticipants?: number;
  tournamentId: string | null;
  tournamentName: string | null;
  tournamentStatus: string | null;
};

export type DashboardLeaderboardEntry = {
  roundId: string;
  roundName: string;
  startDate: string;
  isComplete: boolean;
  tournamentId: string | null;
  tournamentName: string | null;
  accountId: string;
  username: string;
  firstName: string;
  lastName: string;
  totalStrokes: number;
  scoreToPar: number;
  lastUpdated: string;
  position: number;
};

export type DashboardOverviewResponse = {
  overview: DashboardOverviewMetrics;
  memberships: DashboardMembershipSummary[];
  payments: DashboardPaymentSummary[];
  revenue: DashboardRevenueSummary[];
  teeTimeUtilization: DashboardTeeTimeUtilization[];
  playerPerformance: DashboardPlayerPerformance[];
  handicapProgression: DashboardHandicapProgression[];
  tournaments: DashboardTournamentSummary[];
  rounds: DashboardRoundSummary[];
  leaderboards: DashboardLeaderboardEntry[];
};

const safeArray = <T>(value: unknown): T[] => {
  if (Array.isArray(value)) return value as T[];
  return [];
};

const toNumber = (value: unknown, fallback = 0) => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
};

const toStringOrNull = (value: unknown) => {
  if (typeof value === "string") return value;
  return value === null || value === undefined ? null : String(value);
};

const toBoolean = (value: unknown) => Boolean(value);

// `data.overview` was being cast straight into this camelCase type with no
// actual field mapping -- the backend's wire contract is snake_case by
// default (see serialize_response's use_camel_case=False default), so every
// stat card reading from it was silently falling back to 0/undefined. Every
// other section in this file (memberships, payments, revenue, ...) already
// goes through its own normalize* function; this one was just missing.
const normalizeOverviewMetrics = (
  item: Record<string, unknown>,
): DashboardOverviewMetrics => ({
  golferAccounts: toNumber(item.golferAccounts ?? item.golfer_accounts),
  appUsers: toNumber(item.appUsers ?? item.app_users),
  teeTimeRevenueMonthByTeeDate: toNumber(item.teeTimeRevenueMonthByTeeDate ?? item.tee_time_revenue_month_by_tee_date),
  confirmedTeeTimeBookingsMonth: toNumber(item.confirmedTeeTimeBookingsMonth ?? item.confirmed_tee_time_bookings_month),
  paystackRevenueThisYear: toNumber(item.paystackRevenueThisYear ?? item.paystack_revenue_this_year),
  manualRevenueThisYear: toNumber(item.manualRevenueThisYear ?? item.manual_revenue_this_year),
  walletSpendThisYear: toNumber(item.walletSpendThisYear ?? item.wallet_spend_this_year),
  paystackRevenueTotal: toNumber(item.paystackRevenueTotal ?? item.paystack_revenue_total),
  manualRevenueTotal: toNumber(item.manualRevenueTotal ?? item.manual_revenue_total),
  walletSpendTotal: toNumber(item.walletSpendTotal ?? item.wallet_spend_total),
  pendingRevenue: toNumber(item.pendingRevenue ?? item.pending_revenue),
  totalAccounts: toNumber(item.totalAccounts ?? item.total_accounts),
  activeAccounts: toNumber(item.activeAccounts ?? item.active_accounts),
  verifiedAccounts: toNumber(item.verifiedAccounts ?? item.verified_accounts),
  totalGolfers: toNumber(item.totalGolfers ?? item.total_golfers),
  totalMembershipPlans: toNumber(item.totalMembershipPlans ?? item.total_membership_plans),
  activeMembershipPlans: toNumber(item.activeMembershipPlans ?? item.active_membership_plans),
  totalMemberships: toNumber(item.totalMemberships ?? item.total_memberships),
  activeMemberships: toNumber(item.activeMemberships ?? item.active_memberships),
  pendingMemberships: toNumber(item.pendingMemberships ?? item.pending_memberships),
  cancelledMemberships: toNumber(item.cancelledMemberships ?? item.cancelled_memberships),
  totalPayments: toNumber(item.totalPayments ?? item.total_payments),
  successfulPayments: toNumber(item.successfulPayments ?? item.successful_payments),
  pendingPayments: toNumber(item.pendingPayments ?? item.pending_payments),
  failedPayments: toNumber(item.failedPayments ?? item.failed_payments),
  totalPaymentAmount: toNumber(item.totalPaymentAmount ?? item.total_payment_amount),
  membershipRevenue: toNumber(item.membershipRevenue ?? item.membership_revenue),
  totalTeeTimeBookings: toNumber(item.totalTeeTimeBookings ?? item.total_tee_time_bookings),
  confirmedTeeTimeBookings: toNumber(
    item.confirmedTeeTimeBookings ?? item.confirmed_tee_time_bookings,
  ),
  cancelledTeeTimeBookings: toNumber(
    item.cancelledTeeTimeBookings ?? item.cancelled_tee_time_bookings,
  ),
  pendingTeeTimeBookings: toNumber(item.pendingTeeTimeBookings ?? item.pending_tee_time_bookings),
  teeTimeRevenue: toNumber(item.teeTimeRevenue ?? item.tee_time_revenue),
  totalRounds: toNumber(item.totalRounds ?? item.total_rounds),
  completedRounds: toNumber(item.completedRounds ?? item.completed_rounds),
  totalPracticeSessions: toNumber(item.totalPracticeSessions ?? item.total_practice_sessions),
  totalTournaments: toNumber(item.totalTournaments ?? item.total_tournaments),
  activeTournaments: toNumber(item.activeTournaments ?? item.active_tournaments),
  totalTournamentRegistrations: toNumber(
    item.totalTournamentRegistrations ?? item.total_tournament_registrations,
  ),
  confirmedTournamentRegistrations: toNumber(
    item.confirmedTournamentRegistrations ?? item.confirmed_tournament_registrations,
  ),
  totalNotifications: toNumber(item.totalNotifications ?? item.total_notifications),
  unreadNotifications: toNumber(item.unreadNotifications ?? item.unread_notifications),
  totalMessages: toNumber(item.totalMessages ?? item.total_messages),
  activeSessions: toNumber(item.activeSessions ?? item.active_sessions),
  totalWalletBalance: toNumber(item.totalWalletBalance ?? item.total_wallet_balance),
  fundedWallets: toNumber(item.fundedWallets ?? item.funded_wallets),
  walletTopupsToday: toNumber(item.walletTopupsToday ?? item.wallet_topups_today),
  walletTopupsThisWeek: toNumber(item.walletTopupsThisWeek ?? item.wallet_topups_this_week),
  walletSpendThisWeek: toNumber(item.walletSpendThisWeek ?? item.wallet_spend_this_week),
});

const normalizeMembershipSummary = (
  item: Record<string, unknown>,
): DashboardMembershipSummary => ({
  membershipPlanId: String(item.membershipPlanId ?? item.membership_plan_id ?? ""),
  planName: String(item.planName ?? item.plan_name ?? ""),
  membershipType: String(item.membershipType ?? item.membership_type ?? ""),
  durationMonths: toNumber(item.durationMonths ?? item.duration_months),
  basePrice: toNumber(item.basePrice ?? item.base_price),
  finalPrice: toNumber(item.finalPrice ?? item.final_price),
  discountPercentage: toNumber(item.discountPercentage ?? item.discount_percentage),
  benefits:
    item.benefits && typeof item.benefits === "object"
      ? (item.benefits as Record<string, unknown>)
      : {},
  totalMembers: toNumber(item.totalMembers ?? item.total_members),
  activeMembers: toNumber(item.activeMembers ?? item.active_members),
  pendingMembers: toNumber(item.pendingMembers ?? item.pending_members),
  cancelledMembers: toNumber(item.cancelledMembers ?? item.cancelled_members),
  expiredMembers: toNumber(item.expiredMembers ?? item.expired_members),
  totalRevenue: toNumber(item.totalRevenue ?? item.total_revenue),
  firstStartDate: toStringOrNull(item.firstStartDate ?? item.first_start_date),
  lastEndDate: toStringOrNull(item.lastEndDate ?? item.last_end_date),
});

const normalizePaymentSummary = (item: Record<string, unknown>): DashboardPaymentSummary => ({
  paymentDate: toStringOrNull(item.paymentDate ?? item.payment_date) ?? "",
  totalPayments: toNumber(item.totalPayments ?? item.total_payments),
  successfulPayments: toNumber(item.successfulPayments ?? item.successful_payments),
  pendingPayments: toNumber(item.pendingPayments ?? item.pending_payments),
  failedPayments: toNumber(item.failedPayments ?? item.failed_payments),
  refundedPayments: toNumber(item.refundedPayments ?? item.refunded_payments),
  totalSuccessAmount: toNumber(item.totalSuccessAmount ?? item.total_success_amount),
  grossAmount: toNumber(item.grossAmount ?? item.gross_amount),
  paystackAmount: toNumber(item.paystackAmount ?? item.paystack_amount),
  manualAmount: toNumber(item.manualAmount ?? item.manual_amount),
  walletSpendAmount: toNumber(item.walletSpendAmount ?? item.wallet_spend_amount),
});

const normalizeRevenueSummary = (item: Record<string, unknown>): DashboardRevenueSummary => ({
  revenueMonth: toStringOrNull(item.revenueMonth ?? item.revenue_month) ?? "",
  totalBookings: toNumber(item.totalBookings ?? item.total_bookings),
  totalRevenue: toNumber(item.totalRevenue ?? item.total_revenue),
  averageBookingValue: toNumber(item.averageBookingValue ?? item.average_booking_value),
  uniqueCustomers: toNumber(item.uniqueCustomers ?? item.unique_customers),
  totalPlayers: toNumber(item.totalPlayers ?? item.total_players),
  averageGroupSize: toNumber(item.averageGroupSize ?? item.average_group_size),
});

const normalizeTeeTimeUtilization = (
  item: Record<string, unknown>,
): DashboardTeeTimeUtilization => ({
  teeDate: toStringOrNull(item.teeDate ?? item.tee_date) ?? "",
  teeHour: toNumber(item.teeHour ?? item.tee_hour),
  totalTeeTimes: toNumber(item.totalTeeTimes ?? item.total_tee_times),
  bookedTeeTimes: toNumber(item.bookedTeeTimes ?? item.booked_tee_times),
  utilizationPercentage: toNumber(item.utilizationPercentage ?? item.utilization_percentage),
  averagePrice:
    item.averagePrice !== undefined || item.average_price !== undefined
      ? toNumber(item.averagePrice ?? item.average_price)
      : null,
  totalRevenue:
    item.totalRevenue !== undefined || item.total_revenue !== undefined
      ? toNumber(item.totalRevenue ?? item.total_revenue)
      : null,
  averageGroupSize:
    item.averageGroupSize !== undefined || item.average_group_size !== undefined
      ? toNumber(item.averageGroupSize ?? item.average_group_size)
      : null,
});

const normalizePlayerPerformance = (
  item: Record<string, unknown>,
): DashboardPlayerPerformance => ({
  accountId: String(item.accountId ?? item.account_id ?? ""),
  username: String(item.username ?? ""),
  firstName: String(item.firstName ?? item.first_name ?? ""),
  lastName: String(item.lastName ?? item.last_name ?? ""),
  handicap: item.handicap !== undefined && item.handicap !== null ? toNumber(item.handicap) : null,
  totalRounds: toNumber(item.totalRounds ?? item.total_rounds),
  averageScore:
    item.averageScore !== undefined || item.average_score !== undefined
      ? toNumber(item.averageScore ?? item.average_score)
      : null,
  bestScore:
    item.bestScore !== undefined || item.best_score !== undefined
      ? toNumber(item.bestScore ?? item.best_score)
      : null,
  worstScore:
    item.worstScore !== undefined || item.worst_score !== undefined
      ? toNumber(item.worstScore ?? item.worst_score)
      : null,
  roundsUnderPar: toNumber(item.roundsUnderPar ?? item.rounds_under_par),
  roundsPar: toNumber(item.roundsPar ?? item.rounds_par),
  roundsOverPar: toNumber(item.roundsOverPar ?? item.rounds_over_par),
  underParPercentage:
    item.underParPercentage !== undefined || item.under_par_percentage !== undefined
      ? toNumber(item.underParPercentage ?? item.under_par_percentage)
      : null,
  lastRoundDate: toStringOrNull(item.lastRoundDate ?? item.last_round_date),
  firstRoundDate: toStringOrNull(item.firstRoundDate ?? item.first_round_date),
});

const normalizeHandicapProgression = (
  item: Record<string, unknown>,
): DashboardHandicapProgression => ({
  accountId: String(item.accountId ?? item.account_id ?? ""),
  username: String(item.username ?? ""),
  firstName: String(item.firstName ?? item.first_name ?? ""),
  lastName: String(item.lastName ?? item.last_name ?? ""),
  roundDate: toStringOrNull(item.roundDate ?? item.round_date) ?? "",
  strokes: toNumber(item.strokes),
  parTotal: toNumber(item.parTotal ?? item.par_total),
  scoreToPar: toNumber(item.scoreToPar ?? item.score_to_par),
  currentHandicap:
    item.currentHandicap !== undefined || item.current_handicap !== undefined
      ? toNumber(item.currentHandicap ?? item.current_handicap)
      : null,
  previousScore:
    item.previousScore !== undefined || item.previous_score !== undefined
      ? toNumber(item.previousScore ?? item.previous_score)
      : null,
  scoreChange:
    item.scoreChange !== undefined || item.score_change !== undefined
      ? toNumber(item.scoreChange ?? item.score_change)
      : null,
});

const normalizeTournamentSummary = (
  item: Record<string, unknown>,
): DashboardTournamentSummary => ({
  tournamentId: String(item.tournamentId ?? item.tournament_id ?? ""),
  tournamentName: String(item.tournamentName ?? item.tournament_name ?? ""),
  format: String(item.format ?? ""),
  status: String(item.status ?? ""),
  startDate: toStringOrNull(item.startDate ?? item.start_date) ?? "",
  endDate: toStringOrNull(item.endDate ?? item.end_date) ?? "",
  numberOfRounds: toNumber(item.numberOfRounds ?? item.number_of_rounds),
  isActive: toBoolean(item.isActive ?? item.is_active),
  scheduledRounds: toNumber(item.scheduledRounds ?? item.scheduled_rounds),
  completedRounds: toNumber(item.completedRounds ?? item.completed_rounds),
  remainingRounds: toNumber(item.remainingRounds ?? item.remaining_rounds),
  firstRoundDate: toStringOrNull(item.firstRoundDate ?? item.first_round_date),
  lastRoundDate: toStringOrNull(item.lastRoundDate ?? item.last_round_date),
  totalRegistrations: toNumber(item.totalRegistrations ?? item.total_registrations),
  confirmedRegistrations: toNumber(item.confirmedRegistrations ?? item.confirmed_registrations),
  pendingRegistrations: toNumber(item.pendingRegistrations ?? item.pending_registrations),
  cancelledRegistrations: toNumber(item.cancelledRegistrations ?? item.cancelled_registrations),
  totalTeams: toNumber(item.totalTeams ?? item.total_teams),
  recordedResults: toNumber(item.recordedResults ?? item.recorded_results),
});

const normalizeRoundSummary = (item: Record<string, unknown>): DashboardRoundSummary => ({
  roundId: String(item.roundId ?? item.round_id ?? ""),
  roundName: String(item.roundName ?? item.round_name ?? ""),
  roundType: String(item.roundType ?? item.round_type ?? ""),
  startDate: toStringOrNull(item.startDate ?? item.start_date) ?? "",
  startTime: toStringOrNull(item.startTime ?? item.start_time),
  endDate: toStringOrNull(item.endDate ?? item.end_date),
  holeType: String(item.holeType ?? item.hole_type ?? ""),
  holeCount: toNumber(item.holeCount ?? item.hole_count),
  isComplete: toBoolean(item.isComplete ?? item.is_complete),
  createdBy: String(item.createdBy ?? item.created_by ?? ""),
  participantCount: toNumber(item.participantCount ?? item.participant_count),
  activeParticipants: toNumber(item.activeParticipants ?? item.active_participants),
  completedParticipants: toNumber(item.completedParticipants ?? item.completed_participants),
  invitedParticipants: toNumber(item.invitedParticipants ?? item.invited_participants),
  totalParticipants:
    item.totalParticipants !== undefined || item.total_participants !== undefined
      ? toNumber(item.totalParticipants ?? item.total_participants)
      : undefined,
  tournamentId: toStringOrNull(item.tournamentId ?? item.tournament_id),
  tournamentName: toStringOrNull(item.tournamentName ?? item.tournament_name),
  tournamentStatus: toStringOrNull(item.tournamentStatus ?? item.tournament_status),
});

// `/dashboard/overview` returns `leaderboards` as one entry per ACTIVE ROUND
// (round-level fields + a nested `leaderboard` array of per-player rows), not
// a flat list of player entries — flatten here so callers get the shape
// `DashboardLeaderboardEntry` promises.
const normalizeLeaderboardEntries = (value: unknown): DashboardLeaderboardEntry[] => {
  if (!Array.isArray(value)) return [];

  const entries: DashboardLeaderboardEntry[] = [];
  for (const rawRound of value) {
    const round = rawRound as Record<string, unknown>;
    const roundId = String(round.roundId ?? round.round_id ?? "");
    const roundName = String(round.roundName ?? round.round_name ?? "");
    const startDate = toStringOrNull(round.startDate ?? round.start_date) ?? "";
    const isComplete = toBoolean(round.isComplete ?? round.is_complete);
    const tournamentId = toStringOrNull(round.tournamentId ?? round.tournament_id);
    const tournamentName = toStringOrNull(round.tournamentName ?? round.tournament_name);

    const rawEntries = round.leaderboard ?? round.leaderboards;
    if (!Array.isArray(rawEntries)) continue;

    for (const rawEntry of rawEntries) {
      const item = rawEntry as Record<string, unknown>;
      entries.push({
        roundId,
        roundName,
        startDate,
        isComplete,
        tournamentId,
        tournamentName,
        accountId: String(item.accountId ?? item.account_id ?? ""),
        username: String(item.username ?? ""),
        firstName: String(item.firstName ?? item.first_name ?? ""),
        lastName: String(item.lastName ?? item.last_name ?? ""),
        totalStrokes: toNumber(item.totalStrokes ?? item.total_strokes),
        scoreToPar: toNumber(item.scoreToPar ?? item.score_to_par),
        lastUpdated: toStringOrNull(item.lastUpdated ?? item.last_updated) ?? "",
        position: toNumber(item.position),
      });
    }
  }

  return entries;
};

export const getDashboardOverview = async (): Promise<DashboardOverviewResponse> => {
  const response = await apiClient.get("/dashboard/overview");
  const payload = response.data;

  const data = payload?.data ?? payload ?? {};

  const overview: DashboardOverviewMetrics = normalizeOverviewMetrics(data.overview ?? {});

  return {
    overview,
    memberships: Array.isArray(data.memberships)
      ? data.memberships.map((item: Record<string, unknown>) =>
          normalizeMembershipSummary(item),
        )
      : [],
    payments: Array.isArray(data.payments)
      ? data.payments.map((item: Record<string, unknown>) => normalizePaymentSummary(item))
      : [],
    revenue: Array.isArray(data.revenue)
      ? data.revenue.map((item: Record<string, unknown>) => normalizeRevenueSummary(item))
      : [],
    teeTimeUtilization: Array.isArray(data.teeTimeUtilization ?? data.tee_time_utilization)
      ? (data.teeTimeUtilization ?? data.tee_time_utilization).map((item: Record<string, unknown>) =>
          normalizeTeeTimeUtilization(item),
        )
      : [],
    playerPerformance: Array.isArray(data.playerPerformance ?? data.player_performance)
      ? (data.playerPerformance ?? data.player_performance).map((item: Record<string, unknown>) =>
          normalizePlayerPerformance(item),
        )
      : [],
    handicapProgression: Array.isArray(data.handicapProgression ?? data.handicap_progression)
      ? (data.handicapProgression ?? data.handicap_progression).map((item: Record<string, unknown>) =>
          normalizeHandicapProgression(item),
        )
      : [],
    tournaments: Array.isArray(data.tournaments)
      ? data.tournaments.map((item: Record<string, unknown>) => normalizeTournamentSummary(item))
      : [],
    rounds: Array.isArray(data.rounds)
      ? data.rounds.map((item: Record<string, unknown>) => normalizeRoundSummary(item))
      : [],
    leaderboards: normalizeLeaderboardEntries(data.leaderboards),
  };
};

export type AppUsage = {
  days: number;
  start: string;
  end: string;
  totals: {
    app_users: number;
    active_7d: number;
    active_30d: number;
    members: number;
    members_on_app: number;
    push_reachable: number;
  };
  platforms: Array<{ platform: string; users: number }>;
  versions: Array<{ version: string; users: number }>;
  daily: Array<{ day: string; signups: number; activations: number; new_app_users: number }>;
};

/** Who uses the mobile app (GET /dashboard/app-usage/). */
/** Last `days` days, or one day / a range with `start` and `end` (YYYY-MM-DD). */
export type AppUsagePeriod = { days?: number; start?: string; end?: string };

export const getAppUsage = async (period: AppUsagePeriod = { days: 30 }): Promise<AppUsage> => {
  const response = await apiClient.get("/dashboard/app-usage/", { params: period });
  return (response.data?.data ?? response.data) as AppUsage;
};

/** The same statistics as a file (GET /dashboard/app-usage/export/). */
/** `group` matches the page's chart: a daily or a weekly table in the file. */
export const downloadAppUsage = async (period: AppUsagePeriod, format: "xlsx" | "pdf", group: string): Promise<Blob> => {
  const response = await apiClient.get<Blob>("/dashboard/app-usage/export/", { params: { ...period, format, group }, responseType: "blob" });
  return response.data;
};

export type RoundsFilters = {
  search?: string;
  type?: "regular" | "tournament";
  isComplete?: boolean;
  page?: number;
  pageSize?: number;
};

export type DashboardRoundsListResult = {
  items: DashboardRoundSummary[];
  total: number;
  page: number;
  pageSize: number;
};

export const getRounds = async (filters: RoundsFilters = {}): Promise<DashboardRoundsListResult> => {
  const params = new URLSearchParams();

  if (filters.search) {
    params.set("search", filters.search);
  }
  if (filters.type) {
    params.set("type", filters.type);
  }
  if (typeof filters.isComplete === "boolean") {
    params.set("is_complete", String(filters.isComplete));
  }
  if (filters.page) {
    params.set("page", String(filters.page));
  }
  if (filters.pageSize) {
    params.set("pageSize", String(filters.pageSize));
  }

  const queryString = params.toString();
  const response = await apiClient.get(`/rounds${queryString ? `?${queryString}` : ""}`);
  const payload = response.data?.data ?? response.data?.rounds ?? response.data ?? [];
  const rows = safeArray<Record<string, unknown>>(payload).map((item) => ({
    roundId: String(item.id ?? item.roundId ?? ""),
    roundName: String(item.name ?? item.roundName ?? ""),
    roundType: String(item.type ?? item.roundType ?? ""),
    startDate: String(item.startDate ?? item.start_date ?? ""),
    startTime: (item.startTime ?? item.start_time ?? null) as string | null,
    endDate: (item.endDate ?? item.end_date ?? null) as string | null,
    holeType: String(item.holeType ?? item.hole_type ?? ""),
    holeCount: Number(item.holeCount ?? item.hole_count ?? 0),
    isComplete: Boolean(item.isComplete ?? item.is_complete ?? false),
    createdBy: String(item.createdBy ?? item.created_by ?? ""),
    participantCount: Number(
      item.participantCount ??
        item.participant_count ??
        item.totalParticipants ??
        item.total_participants ??
        item.playerCount ??
        item.player_count ??
        0,
    ),
    activeParticipants: Number(item.activeParticipants ?? item.active_participants ?? 0),
    completedParticipants: Number(item.completedParticipants ?? item.completed_participants ?? 0),
    invitedParticipants: Number(item.invitedParticipants ?? item.invited_participants ?? 0),
    totalParticipants: Number(
      item.totalParticipants ??
        item.total_participants ??
        item.participant_count ??
        item.participantCount ??
        0,
    ),
    tournamentId:
      (item.tournamentId ??
        item.tournament_id ??
        (item.tournament && typeof item.tournament === "object" && item.tournament !== null
          ? (item.tournament as Record<string, unknown>).id
          : null) ??
        null) as string | null,
    tournamentName:
      (item.tournamentName ??
        item.tournament_name ??
        (item.tournament && typeof item.tournament === "object" && item.tournament !== null
          ? (item.tournament as Record<string, unknown>).name
          : null) ??
        null) as string | null,
    tournamentStatus:
      (item.tournamentStatus ??
        item.tournament_status ??
        (item.tournament && typeof item.tournament === "object" && item.tournament !== null
          ? (item.tournament as Record<string, unknown>).status
          : null) ??
        null) as string | null,
  }));

  const meta = response.data?.meta ?? {};
  return {
    items: rows,
    total: Number(response.data?.total ?? meta.total ?? rows.length),
    page: Number(response.data?.page ?? meta.page ?? filters.page ?? 1),
    pageSize: Number(response.data?.pageSize ?? meta.pageSize ?? filters.pageSize ?? (rows.length || 1)),
  };
};

export type RoundStandingScore = {
  id: string;
  roundId: string;
  accountId: string;
  teeBoxId: string | null;
  holeNumber: number;
  strokes: number;
  notes: string | null;
  createdAt: string;
  updatedAt: string;
  par: number | null;
  hcp: number | null;
  net: number | null;
};

export type RoundStandingParticipant = {
  id: string;
  accountId: string;
  status: string | null;
  firstName: string | null;
  lastName: string | null;
  username?: string | null;
  profileImageUrl: string | null;
  handicap: number | null;
  scores: RoundStandingScore[];
  totalStrokes: number | null;
  scoreToPar?: number | null;
  holesCompleted?: number | null;
  position?: number | null;
};

export type RoundStandings = {
  id: string;
  name: string;
  type: string | null;
  gameFormatId: string | null;
  code: string | null;
  holeType: string | null;
  holeCount: number | null;
  startingHole: number | null;
  startDate: string | null;
  startTime: string | null;
  endDate: string | null;
  notes: string | null;
  isComplete: boolean;
  createdBy: string | null;
  createdAt: string | null;
  updatedAt: string | null;
  roundSettings: string | null;
  tournamentId?: string | null;
  tournament_id?: string | null;
  tournamentName?: string | null;
  tournament_name?: string | null;
  participants: RoundStandingParticipant[];
};

const toParticipantArray = (value: unknown): RoundStandingParticipant[] => {
  if (!Array.isArray(value)) return [];
  return value.map((item) => {
    const record = item as Record<string, unknown>;
    const scores = Array.isArray(record.scores)
      ? (record.scores as Array<Record<string, unknown>>).map((score) => {
          const teeBoxSource = score.teeBoxId ?? score.tee_box_id ?? null
          return {
            id: String(score.id ?? ""),
            roundId: String(score.roundId ?? score.round_id ?? ""),
            accountId: String(score.accountId ?? score.account_id ?? ""),
            teeBoxId: teeBoxSource !== undefined && teeBoxSource !== null ? String(teeBoxSource) : null,
            holeNumber: Number(score.holeNumber ?? score.hole_number ?? 0),
            strokes: Number(score.strokes ?? 0),
            notes: (score.notes as string) ?? null,
            createdAt: String(score.createdAt ?? score.created_at ?? ""),
            updatedAt: String(score.updatedAt ?? score.updated_at ?? ""),
            par: score.par !== undefined && score.par !== null ? Number(score.par) : null,
            hcp: score.hcp !== undefined && score.hcp !== null ? Number(score.hcp) : null,
            net: score.net !== undefined && score.net !== null ? Number(score.net) : null,
          }
        })
      : [];

    return {
      id: String(record.id ?? ""),
      accountId: String(record.accountId ?? record.account_id ?? ""),
      status: (record.status as string) ?? null,
      firstName: (record.firstName ?? record.first_name ?? null) as string | null,
      lastName: (record.lastName ?? record.last_name ?? null) as string | null,
      username: (record.username as string) ?? null,
      profileImageUrl: (record.profileImageUrl ?? record.profile_image_url ?? null) as string | null,
      handicap:
        record.handicap !== undefined && record.handicap !== null ? Number(record.handicap) : null,
      scores,
      totalStrokes:
        record.totalStrokes !== undefined && record.totalStrokes !== null
          ? Number(record.totalStrokes)
          : record.total_strokes !== undefined && record.total_strokes !== null
          ? Number(record.total_strokes)
          : null,
      scoreToPar:
        record.scoreToPar !== undefined && record.scoreToPar !== null
          ? Number(record.scoreToPar)
          : record.score_to_par !== undefined && record.score_to_par !== null
          ? Number(record.score_to_par)
          : null,
      holesCompleted:
        record.holesCompleted !== undefined && record.holesCompleted !== null
          ? Number(record.holesCompleted)
          : record.holes_completed !== undefined && record.holes_completed !== null
          ? Number(record.holes_completed)
          : null,
      position:
        record.position !== undefined && record.position !== null ? Number(record.position) : null,
    };
  });
};

export const getRoundStandings = async (roundId: string): Promise<RoundStandings> => {
  const response = await apiClient.get(`/dashboard/rounds/${roundId}/standings`);
  const payload = response.data?.data ?? response.data ?? {};

  return {
    id: String(payload.id ?? roundId),
    name: (payload.name as string) ?? "Round",
    type: (payload.type as string) ?? null,
    gameFormatId: (payload.gameFormatId ?? payload.game_format_id ?? null) as string | null,
    code: (payload.code as string) ?? null,
    holeType: (payload.holeType ?? payload.hole_type ?? null) as string | null,
    holeCount:
      payload.holeCount !== undefined && payload.holeCount !== null
        ? Number(payload.holeCount)
        : payload.hole_count !== undefined && payload.hole_count !== null
        ? Number(payload.hole_count)
        : null,
    startingHole:
      payload.startingHole !== undefined && payload.startingHole !== null
        ? Number(payload.startingHole)
        : payload.starting_hole !== undefined && payload.starting_hole !== null
        ? Number(payload.starting_hole)
        : null,
    startDate: (payload.startDate ?? payload.start_date ?? null) as string | null,
    startTime: (payload.startTime ?? payload.start_time ?? null) as string | null,
    endDate: (payload.endDate ?? payload.end_date ?? null) as string | null,
    notes: (payload.notes as string) ?? null,
    isComplete: Boolean(payload.isComplete ?? payload.is_complete ?? false),
    createdBy: (payload.createdBy ?? payload.created_by ?? null) as string | null,
    createdAt: (payload.createdAt ?? payload.created_at ?? null) as string | null,
    updatedAt: (payload.updatedAt ?? payload.updated_at ?? null) as string | null,
    roundSettings: (payload.roundSettings ?? payload.round_settings ?? null) as string | null,
    tournamentId: (payload.tournamentId ?? payload.tournament_id ?? null) as string | null,
    tournamentName: (payload.tournamentName ?? payload.tournament_name ?? null) as string | null,
    participants: toParticipantArray(payload.participants),
  };
};
