import React from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronLeft } from "lucide-react-native";
import { Button } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { EventBoard } from "../../features/leaderboard/EventBoard";

/**
 * Full-screen tournament live standings — the "livescore" surface.
 *
 * Reached three ways: tapped through from the tournament detail screen, opened
 * as a sheet from the dashboard, or arrived at by deep link from a
 * `tournament_live_score` notification. The deep link may also scope straight
 * to one round (`round=2`), which is what a "R2 leaders" notification sends.
 */
export default function PlayerTournamentScoreboardScreen() {
  const { workspace } = useAuth();
  const params = useLocalSearchParams<{
    tournamentId?: string;
    tournamentName?: string;
    round?: string;
  }>();
  const round = Number(params.round);

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="scoreboard"
      statusBar="light"
      background="brand"
      scroll={false}
      footer={
        <View style={{ paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
          <Button
            tone="outline"
            icon={ChevronLeft}
            label="Back to tournaments"
            onPress={() => router.replace("/player/tournaments")}
          />
        </View>
      }
    >
      <EventBoard
        tournamentId={params.tournamentId ?? ""}
        fallbackName={params.tournamentName ?? "Tournament"}
        initialRound={Number.isFinite(round) && round > 0 ? round : null}
      />
    </RoleScreen>
  );
}
