"use client";

import {
  createContext,
  useEffect,
  useContext,
  useMemo,
  type PropsWithChildren,
  type ReactElement,
} from "react";

import {
  buildDerivedCollections,
  useDashboardData,
  type DashboardQueryData,
} from "@/hooks/api/use-dashboard-data";
import {
  useDashboardRealtime,
  type DashboardRealtimeSnapshot,
} from "@/hooks/use-dashboard-realtime";

type DashboardDataRefetch = ReturnType<typeof useDashboardData>["refetch"];

type DashboardDataContextValue = {
  data: DashboardQueryData | undefined;
  isError: boolean;
  isFetching: boolean;
  refetch: DashboardDataRefetch;
};

const DashboardDataContext = createContext<DashboardDataContextValue | undefined>(undefined);

const DASHBOARD_CHANNELS = [
  "dashboard:overview",
  "dashboard:memberships",
  "dashboard:payments",
  "dashboard:revenue",
  "dashboard:tee_time_utilization",
  "dashboard:player_performance",
  "dashboard:handicap_progression",
  "dashboard:tournaments",
  "dashboard:rounds",
  "dashboard:leaderboards",
] as const;

export function DashboardDataProvider({ children }: PropsWithChildren): ReactElement {
  const { data: apiData, isError, isFetching, refetch } = useDashboardData();
  const {
    snapshot,
    subscribeToChannel,
    unsubscribeFromChannel,
    setDashboardOverviewSubscribed,
  } = useDashboardRealtime({ enabled: true });

  useEffect(() => {
    setDashboardOverviewSubscribed(true);
    DASHBOARD_CHANNELS.forEach(subscribeToChannel);
    return () => {
      DASHBOARD_CHANNELS.forEach(unsubscribeFromChannel);
      setDashboardOverviewSubscribed(false);
    };
  }, [setDashboardOverviewSubscribed, subscribeToChannel, unsubscribeFromChannel]);

  const value = useMemo<DashboardDataContextValue>(
    () => ({ data: mergeDashboardData(apiData, snapshot), isError, isFetching, refetch }),
    [apiData, snapshot, isError, isFetching, refetch],
  );

  return (
    <DashboardDataContext.Provider value={value}>
      {children}
    </DashboardDataContext.Provider>
  );
}

export function useDashboardDataContext(): DashboardDataContextValue {
  const context = useContext(DashboardDataContext);
  if (!context) {
    throw new Error("useDashboardDataContext must be used within a DashboardDataProvider");
  }
  return context;
}

function hasSnapshotData(snapshot: DashboardRealtimeSnapshot): boolean {
  return Boolean(
    (snapshot.metrics && Object.keys(snapshot.metrics).length > 0) ||
      (snapshot.membershipPlans && snapshot.membershipPlans.length > 0) ||
      (snapshot.payments && snapshot.payments.length > 0) ||
      (snapshot.revenue && snapshot.revenue.length > 0) ||
      (snapshot.teeTimeUtilisation && snapshot.teeTimeUtilisation.length > 0) ||
      (snapshot.playerPerformance && snapshot.playerPerformance.length > 0) ||
      (snapshot.handicapProgression && snapshot.handicapProgression.length > 0) ||
      (snapshot.tournaments && snapshot.tournaments.length > 0) ||
      (snapshot.rounds && snapshot.rounds.length > 0) ||
      (snapshot.leaderboards && snapshot.leaderboards.length > 0),
  );
}

function mergeDashboardData(
  apiData: DashboardQueryData | undefined,
  snapshot: DashboardRealtimeSnapshot,
): DashboardQueryData | undefined {
  if (!apiData) return undefined;

  const metrics = snapshot.metrics
    ? { ...apiData.metrics, ...snapshot.metrics }
    : apiData.metrics;

  const membershipPlans = snapshot.membershipPlans ?? apiData.membershipPlans;
  const payments = snapshot.payments ?? apiData.payments;
  const revenue = snapshot.revenue ?? apiData.revenue;
  const teeTimeUtilisation = snapshot.teeTimeUtilisation ?? apiData.teeTimeUtilisation;
  const playerPerformance = snapshot.playerPerformance ?? apiData.playerPerformance;
  const handicapProgression = snapshot.handicapProgression ?? apiData.handicapProgression;
  const tournaments = snapshot.tournaments ?? apiData.tournaments;
  const rounds = snapshot.rounds ?? apiData.rounds;
  const leaderboards = snapshot.leaderboards ?? apiData.leaderboards;

  const merged: DashboardQueryData = {
    ...apiData,
    metrics,
    membershipPlans,
    payments,
    revenue,
    teeTimeUtilisation,
    playerPerformance,
    handicapProgression,
    tournaments,
    rounds,
    leaderboards,
  };

  merged.derived = buildDerivedCollections({
    memberships: membershipPlans,
    payments,
    revenue,
    teeTimeUtilization: teeTimeUtilisation,
    playerPerformance,
    handicapProgression,
    tournaments,
    rounds,
    leaderboards,
  });

  merged.hasPartialData = apiData.hasPartialData && !hasSnapshotData(snapshot);

  return merged;
}
