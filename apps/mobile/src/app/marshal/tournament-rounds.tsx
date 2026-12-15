import React, { useCallback } from "react";
import { ActivityIndicator, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronLeft, Flag, TriangleAlert } from "lucide-react-native";
import { Button, EmptyState, ListRow, ScreenHero, Text } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import type { TournamentRound } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { setMarshalTournament } from "../../features/marshal/tournament-store";
import { RoleScreen } from "../../components/role-screen";
import { Entrance } from "../../features/marshal/motion";
import { dateLabel } from "../../features/player/home-data";
import { errorText } from "../../lib/errors";
import { qk, useRefetchStaleOnFocus, useTournamentRounds } from "../../lib/queries";

/**
 * Round picker for a single tournament. Lists the tournament's rounds and hands
 * the chosen round to the store so the scoring screen can mount immediately.
 */
export default function MarshalTournamentRoundsScreen() {
  const { workspace } = useAuth();
  const params = useLocalSearchParams<{ tournamentId?: string; tournamentName?: string }>();
  const tournamentId = params.tournamentId ?? "";
  const tournamentName = params.tournamentName ?? "Tournament";

  const query = useTournamentRounds(tournamentId);
  useRefetchStaleOnFocus(qk.tournamentRounds(tournamentId));
  const rounds = query.data?.rounds ?? [];
  // Rounds are created one at a time, so the planned count can run ahead of
  // the rounds that exist; those are listed as not scheduled yet.
  const plannedRounds = query.data?.tournament?.number_of_rounds ?? 0;
  const holesPerRound = query.data?.tournament?.holes_per_round ?? null;
  const loading = Boolean(tournamentId) && query.isPending;
  const error = !tournamentId
    ? "No tournament selected"
    : query.isError && !query.data
      ? errorText(query.error, "Failed to load rounds")
      : null;
  const refresh = useCallback(() => query.refetch(), [query]);

  function openRound(r: TournamentRound) {
    setMarshalTournament({ tournamentId, tournamentName, round: r });
    router.push("/marshal/tournament-scoring");
  }

  const backToTournaments = () =>
    router.canGoBack() ? router.back() : router.replace("/marshal/tournaments");

  const sorted = [...rounds].sort((a, b) => (a.round_number ?? 0) - (b.round_number ?? 0));
  const totalRounds = Math.max(plannedRounds, ...sorted.map((r) => r.round_number ?? 0), 0);
  const scheduled = new Set(sorted.map((r) => r.round_number));
  const unscheduled = Array.from({ length: totalRounds }, (_, i) => i + 1).filter((n) => !scheduled.has(n));

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="tournaments"
      statusBar="light"
      background="brand"
      onRefresh={refresh}
      footer={
        <View style={{ paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
          <Button tone="outline" icon={ChevronLeft} label="All tournaments" onPress={backToTournaments} />
        </View>
      }
    >
      <ScreenHero
        fill={false}
        eyebrow="Tournament rounds"
        title={tournamentName}
        onBack={backToTournaments}
        backLabel="Back to tournaments"
      >
        {error ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
            <TriangleAlert size={14} strokeWidth={2.4} color={semantic.colors.danger} />
            <Text variant="caption" tone="danger" style={{ flex: 1 }}>{error}</Text>
          </View>
        ) : null}

        {loading ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <ActivityIndicator size="small" color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading rounds…</Text>
          </View>
        ) : rounds.length === 0 ? (
          <EmptyState icon={Flag} iconTone="muted" title="This tournament has no rounds yet." />
        ) : (
          <>
            {sorted.map((r, i) => {
              const complete = r.is_complete === true || (r.status ?? "") === "complete";
              return (
                <Entrance key={r.id} index={i}>
                  <ListRow
                    numeral={r.round_number ?? "-"}
                    iconTone={complete ? "muted" : "brand"}
                    title={`Round ${r.round_number}${totalRounds > 1 ? ` of ${totalRounds}` : ""}`}
                    meta={`${r.holes_per_round ?? holesPerRound ?? 18} holes${
                      r.round_date ?? r.scheduled_date ? ` · ${dateLabel(r.round_date ?? r.scheduled_date)}` : ""
                    }`}
                    status={{ tone: complete ? "muted" : "online", label: complete ? "Complete" : "Open" }}
                    accessibilityLabel={`Round ${r.round_number}${complete ? ", complete" : ""}`}
                    onPress={() => openRound(r)}
                  />
                </Entrance>
              );
            })}
            {unscheduled.map((n, i) => (
              <Entrance key={`slot-${n}`} index={sorted.length + i}>
                <ListRow
                  numeral={n}
                  iconTone="muted"
                  title={`Round ${n} of ${totalRounds}`}
                  meta="Not scheduled yet"
                  accessibilityLabel={`Round ${n}, not scheduled yet`}
                />
              </Entrance>
            ))}
          </>
        )}
      </ScreenHero>
    </RoleScreen>
  );
}
