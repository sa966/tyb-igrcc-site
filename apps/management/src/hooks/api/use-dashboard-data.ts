import { useQuery } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";

import { getDashboardOverview } from "@/api/agents/dashboard";
import type {
  DashboardHandicapProgression,
  DashboardLeaderboardEntry,
  DashboardMembershipSummary,
  DashboardOverviewMetrics,
  DashboardPaymentSummary,
  DashboardPlayerPerformance,
  DashboardRevenueSummary,
  DashboardRoundSummary,
  DashboardTeeTimeUtilization,
  DashboardTournamentSummary,
} from "@/api/agents/dashboard";

export const buildPaymentSeries = (payments: DashboardPaymentSummary[]) => {
  if (!payments.length) {
    return []
  }

  return payments
    .filter((item): item is DashboardPaymentSummary & { paymentDate: string } => Boolean(item?.paymentDate))
    .map((item) => ({
      date: format(parseISO(item.paymentDate), "MMM d"),
      total: item.totalPayments ?? 0,
      gross: item.grossAmount ?? 0,
      successful: item.totalSuccessAmount ?? 0,
      paystack: item.paystackAmount ?? 0,
      manual: item.manualAmount ?? 0,
      pending: item.pendingPayments ?? 0,
    }))
    .reverse()
}

export const buildRevenueSeries = (revenue: DashboardRevenueSummary[]) => {
  if (!revenue.length) return [];

  return revenue
    .filter((item): item is DashboardRevenueSummary & { revenueMonth: string } => Boolean(item?.revenueMonth))
    .map((item) => ({
      month: format(parseISO(item.revenueMonth), "MMM yyyy"),
      totalRevenue: item.totalRevenue ?? 0,
      totalBookings: item.totalBookings ?? 0,
      averageBookingValue: item.averageBookingValue ?? 0,
      averageGroupSize: item.averageGroupSize ?? 0,
    }))
    .reverse();
};

export const buildTeeTimeSummary = (rows: DashboardTeeTimeUtilization[]) => {
  if (!rows.length) {
    return {
      totalSlots: 0,
      bookedSlots: 0,
      utilisation: 0,
      data: [],
    };
  }

  const totals = rows.reduce(
    (acc, row) => {
      acc.totalSlots += row.totalTeeTimes;
      acc.bookedSlots += row.bookedTeeTimes;
      return acc;
    },
    { totalSlots: 0, bookedSlots: 0 }
  );

  const utilisation =
    totals.totalSlots === 0
      ? 0
      : Math.round((totals.bookedSlots / totals.totalSlots) * 100);

  const hourly = rows
    .filter((row) => row.bookedTeeTimes > 0)
    .filter((row): row is DashboardTeeTimeUtilization & { teeDate: string } => Boolean(row?.teeDate))
    .map((row) => ({
      label: `${format(parseISO(row.teeDate), "MMM d")} @ ${String(row.teeHour).padStart(2, "0")}:00`,
      utilisation: row.utilizationPercentage,
      booked: row.bookedTeeTimes,
      total: row.totalTeeTimes,
    }))
    .slice(0, 10);

  return {
    totalSlots: totals.totalSlots,
    bookedSlots: totals.bookedSlots,
    utilisation,
    data: hourly,
  };
};

export type DashboardDerivedCollections = {
  paymentSeries: ReturnType<typeof buildPaymentSeries>;
  revenueSeries: ReturnType<typeof buildRevenueSeries>;
  teeTimeSummary: ReturnType<typeof buildTeeTimeSummary>;
  topMembershipPlans: DashboardMembershipSummary[];
  topPlayers: DashboardPlayerPerformance[];
  handicapTrending: Array<{
    label: string;
    date: string;
    scoreToPar: number;
    scoreChange: number | null;
  }>;
  upcomingTournaments: DashboardTournamentSummary[];
  recentRounds: DashboardRoundSummary[];
  leaderboards: DashboardLeaderboardEntry[];
};

export type DashboardQueryData = {
  metrics: DashboardOverviewMetrics;
  membershipPlans: DashboardMembershipSummary[];
  payments: DashboardPaymentSummary[];
  revenue: DashboardRevenueSummary[];
  teeTimeUtilisation: DashboardTeeTimeUtilization[];
  playerPerformance: DashboardPlayerPerformance[];
  handicapProgression: DashboardHandicapProgression[];
  tournaments: DashboardTournamentSummary[];
  rounds: DashboardRoundSummary[];
  leaderboards: DashboardLeaderboardEntry[];
  derived: DashboardDerivedCollections;
  hasPartialData: boolean;
};

export const buildDerivedCollections = (input: {
  memberships: DashboardMembershipSummary[];
  payments: DashboardPaymentSummary[];
  revenue: DashboardRevenueSummary[];
  teeTimeUtilization: DashboardTeeTimeUtilization[];
  playerPerformance: DashboardPlayerPerformance[];
  handicapProgression: DashboardHandicapProgression[];
  tournaments: DashboardTournamentSummary[];
  rounds: DashboardRoundSummary[];
  leaderboards: DashboardLeaderboardEntry[];
}): DashboardDerivedCollections => {
  const paymentSeries = buildPaymentSeries(input.payments);
  const revenueSeries = buildRevenueSeries(input.revenue);
  const teeTimeSummary = buildTeeTimeSummary(input.teeTimeUtilization);

  const topMembershipPlans = input.memberships
    .slice()
    .sort((a, b) => b.totalMembers - a.totalMembers)
    .slice(0, 4);

  const topPlayers = input.playerPerformance.filter((player) => player.totalRounds > 0).slice(0, 6);

  const handicapTrending = input.handicapProgression.slice(0, 12).map((entry) => ({
    label: `${entry.username}`,
    date: format(parseISO(entry.roundDate), "MMM d"),
    scoreToPar: entry.scoreToPar,
    scoreChange: entry.scoreChange,
  }));

  const upcomingTournaments = input.tournaments
    .slice()
    .sort((a, b) => a.startDate.localeCompare(b.startDate));

  const recentRounds = input.rounds;
  const leaderboardHighlights = input.leaderboards;

  return {
    paymentSeries,
    revenueSeries,
    teeTimeSummary,
    topMembershipPlans,
    topPlayers,
    handicapTrending,
    upcomingTournaments,
    recentRounds,
    leaderboards: leaderboardHighlights,
  };
};

export const createInitialDashboardState = (): DashboardQueryData => ({
  metrics: {},
  membershipPlans: [],
  payments: [],
  revenue: [],
  teeTimeUtilisation: [],
  playerPerformance: [],
  handicapProgression: [],
  tournaments: [],
  rounds: [],
  leaderboards: [],
  derived: {
    paymentSeries: [],
    revenueSeries: [],
    teeTimeSummary: {
      totalSlots: 0,
      bookedSlots: 0,
      utilisation: 0,
      data: [],
    },
    topMembershipPlans: [],
    topPlayers: [],
    handicapTrending: [],
    upcomingTournaments: [],
    recentRounds: [],
    leaderboards: [],
  },
  hasPartialData: true,
});

export function useDashboardData(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ["dashboard", "overview"],
    queryFn: async () => {
      const overview = await getDashboardOverview();

      const derived = buildDerivedCollections({
        memberships: overview.memberships,
        payments: overview.payments,
        revenue: overview.revenue,
        teeTimeUtilization: overview.teeTimeUtilization,
        playerPerformance: overview.playerPerformance,
        handicapProgression: overview.handicapProgression,
        tournaments: overview.tournaments,
        rounds: overview.rounds,
        leaderboards: overview.leaderboards,
      });

      const state: DashboardQueryData = {
        metrics: overview.overview,
        membershipPlans: overview.memberships,
        payments: overview.payments,
        revenue: overview.revenue,
        teeTimeUtilisation: overview.teeTimeUtilization,
        playerPerformance: overview.playerPerformance,
        handicapProgression: overview.handicapProgression,
        tournaments: overview.tournaments,
        rounds: overview.rounds,
        leaderboards: overview.leaderboards,
        derived,
        hasPartialData: false,
      };

      return state;
    },
    placeholderData: createInitialDashboardState,
    staleTime: 1000 * 60 * 5,
    enabled: options?.enabled ?? true,
  });
}
