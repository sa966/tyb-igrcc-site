import React, { useEffect, useMemo, useState } from "react";
import { View } from "react-native";
import { Search } from "lucide-react-native";
import { Field, Text } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { useTournamentStandings } from "../tournament/use-standings";
import { rowsFromScoreboard } from "./adapters";
import { LeaderboardHero, Segmented, type Segment } from "./Chrome";
import { useUpdatedAgo } from "./hooks";
import { LeaderboardView } from "./LeaderboardView";
import { toParLabel, type ScoreMode } from "./model";
import { eventBoardUrl, shareLeaderboard } from "./share";
import { tournamentStatusLabel } from "../../lib/labels";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export interface EventBoardProps {
  tournamentId: string;
  fallbackName?: string;
  /** Deep links can open straight on one round. */
  initialRound?: number | null;
  /** Extra header content (e.g. live event picker). */
  headerExtra?: React.ReactNode;
}

/** Live tournament / event leaderboard (e.g. a PGA PAT qualifier). */
export function EventBoard({ tournamentId, fallbackName = "Tournament", initialRound = null, headerExtra }: EventBoardProps) {
  const { profile } = useAuth();
  const s = useTournamentStandings(tournamentId, fallbackName);
  const { board, setRoundFilter } = s;
  // Socket + polling keep it live while open; this catches returning to it.
  useAutoRefresh(s.reload);
  useEffect(() => {
    if (initialRound != null && initialRound > 0) setRoundFilter(initialRound);
  }, [initialRound, setRoundFilter]);

  const boardMode: ScoreMode = s.entries[0]?.scoring_mode === "net" ? "net" : "gross";
  const [modeChoice, setModeChoice] = useState<ScoreMode | null>(null);
  const mode = modeChoice ?? boardMode;
  const searching = s.query.trim().length > 0;

  const cutIds = useMemo(() => {
    if (s.cutIndex == null) return null;
    return new Set(s.entries.slice(s.cutIndex).map((e) => e.account_id));
  }, [s.entries, s.cutIndex]);

  const rows = useMemo(
    () =>
      board
        ? rowsFromScoreboard({
            board,
            entries: s.filtered,
            roundNumber: s.roundFilter,
            mode,
            meId: profile?.id,
            cutIds: s.roundFilter == null && mode === boardMode ? cutIds : null,
          })
        : [],
    [board, s.filtered, s.roundFilter, mode, profile?.id, cutIds, boardMode],
  );
  const cutBeforeId =
    !searching && s.roundFilter == null && mode === boardMode ? rows.find((r) => r.isCut)?.id ?? null : null;

  const updated = useUpdatedAgo(s.updatedAt);
  const roundSegments: Segment<string>[] = [
    { key: "all", label: "Overall" },
    ...[...s.rounds].sort((a, b) => a.round_number - b.round_number).map((r) => ({ key: String(r.round_number), label: `R${r.round_number}` })),
  ];
  const cr = s.currentRound;
  const eyebrow = cr
    ? `Leaderboard · ${cr.name?.trim() || `Round ${cr.round_number}`}${s.totalRounds > 1 ? ` of ${s.totalRounds}` : ""}`
    : "Leaderboard";
  const leader = rows.find((r) => r.position != null);

  return (
    <LeaderboardView
      hero={
        <LeaderboardHero
          eyebrow={eyebrow}
          title={s.tournamentName}
          subtitle={cr ? (cr.is_complete ? "Round complete" : "In progress") : tournamentStatusLabel(s.tournamentStatus)}
          live={s.live}
          updatedLabel={updated}
          refreshing={s.refreshing}
          onRefresh={() => void s.refresh()}
          onShare={() =>
            shareLeaderboard({
              title: `${s.tournamentName} · live leaderboard`,
              message: `Live leaderboard · ${s.tournamentName}${leader ? `\nLeader: ${leader.name} at ${toParLabel(leader.total)}` : ""}`,
              url: eventBoardUrl(tournamentId),
            })
          }
        >
          {headerExtra}
          <View style={{ flexDirection: "row", gap: spacing.mdg, flexWrap: "wrap" }}>
            {roundSegments.length > 2 ? (
              <Segmented
                accessibilityLabel="Round"
                segments={roundSegments}
                value={s.roundFilter == null ? "all" : String(s.roundFilter)}
                onChange={(k) => setRoundFilter(k === "all" ? null : Number(k))}
              />
            ) : null}
            {boardMode === "net" ? (
              <Segmented<ScoreMode>
                accessibilityLabel="Scoring"
                segments={[
                  { key: "net", label: "Net" },
                  { key: "gross", label: "Gross" },
                ]}
                value={mode}
                onChange={setModeChoice}
              />
            ) : null}
          </View>
        </LeaderboardHero>
      }
      rows={rows}
      loading={s.loading}
      refreshing={s.refreshing}
      error={s.error}
      onRefresh={() => void s.refresh()}
      viewKey={`${s.roundFilter ?? "all"}:${mode}:${s.query}`}
      todayLabel={s.roundFilter != null ? `R${s.roundFilter}` : "Today"}
      cutBeforeId={cutBeforeId}
      emptyTitle={searching ? `No player matches “${s.query.trim()}”` : "No scores posted yet"}
      emptyHint={searching ? undefined : "Standings appear as soon as scorers submit a card."}
      above={
        s.entries.length > 8 ? (
          <Field
            icon={Search}
            value={s.query}
            onChangeText={s.setQuery}
            placeholder="Search player or Membership ID"
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="search"
            clearButtonMode="while-editing"
          />
        ) : undefined
      }
      below={
        <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
          {s.live ? "Live — updates as scorers post" : "Refreshes every 30 seconds"}
          {mode === "net" ? " · Net scores" : ""}
          {"  ·  "}
          <Text variant="caption" style={{ color: semantic.colors.danger, fontWeight: "700" }}>Red</Text> = under par
        </Text>
      }
    />
  );
}
