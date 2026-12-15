import React, { useCallback, useEffect, useMemo, useState } from "react";
import { View } from "react-native";
import { Flame, Watch } from "lucide-react-native";
import { Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { RoundScorecard, RoundWithScores } from "@tyb/schema";
import { ScorecardCard, scorecardHoleNumbers, shareScorecard } from "../../features/round/ScorecardCard";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { createScoreSocket } from "../../lib/ws";
import { useActiveRound } from "../../features/round/store";
import { RoleScreen } from "../../components/role-screen";
import { EventLeaderboard } from "../../features/tournament/event-leaderboard";
import { roundScoringFormat, rowsFromRound } from "../../features/leaderboard/adapters";
import { LeaderboardHero, Segmented } from "../../features/leaderboard/Chrome";
import { useUpdatedAgo } from "../../features/leaderboard/hooks";
import { LeaderboardView } from "../../features/leaderboard/LeaderboardView";
import { pointsLabel, toParColor, toParLabel, type LeaderRow, type ScoreMode } from "../../features/leaderboard/model";
import { roundFollowUrl, shareLeaderboard } from "../../features/leaderboard/share";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** Longest run of consecutive birdies in a row's card — a small "hot
 *  streak" flag on the leader highlight. */
function birdieStreak(row: LeaderRow | undefined): number {
  let best = 0;
  let current = 0;
  for (const h of row?.holes ?? []) {
    if (h.strokes != null && h.par != null && h.strokes === h.par - 1) {
      current += 1;
      best = Math.max(best, current);
    } else if (h.strokes != null) {
      current = 0;
    }
  }
  return best;
}

export default function ScoreboardScreen() {
  const { workspace, profile } = useAuth();
  const round = useActiveRound();
  const [board, setBoard] = useState<RoundWithScores | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [live, setLive] = useState(false);
  const [modeChoice, setModeChoice] = useState<ScoreMode | null>(null);
  const [card, setCard] = useState<RoundScorecard | null>(null);
  const roundId = round?.id;

  // Never clears what's on screen on failure — a flaky refresh shows an
  // error banner over the last good board instead of blanking it.
  const load = useCallback(async () => {
    if (!roundId) return;
    try {
      const next = await client().getRoundWithScores(roundId);
      setBoard(next);
      setError(null);
      // The full card (HCP, net, CR/slope) shown when a player is tapped; best effort.
      client().getRoundScorecard(roundId).then(setCard).catch(() => {});
      setUpdatedAt(Date.now());
    } catch (e) {
      setError(`Couldn't refresh the leaderboard. ${serverErrorMessage(e) ?? "Check your connection."}`);
    } finally {
      setLoading(false);
    }
  }, [roundId]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await load();
    } finally {
      setRefreshing(false);
    }
  }, [load]);

  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  // Live updates: the backend broadcasts every score write on this round's
  // channel; refetch (debounced) when one lands.
  useEffect(() => {
    if (!roundId) return;
    let cancelled = false;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;
    const socket = (async () => {
      // The socket fetches a fresh access token itself on every (re)connect.
      if (cancelled) return null;
      const s = createScoreSocket({
        onStateChange: (state) => setLive(state === "open"),
        onEvent: (event) => {
          if (event.type !== "round_score_event") return;
          if (debounceTimer) clearTimeout(debounceTimer);
          debounceTimer = setTimeout(() => void load(), 500);
        },
      });
      s.open();
      s.subscribe(`round:${roundId}:score_events`);
      return s;
    })();
    return () => {
      cancelled = true;
      if (debounceTimer) clearTimeout(debounceTimer);
      void socket.then((s) => s?.close());
    };
  }, [roundId, load]);

  const boardMode: ScoreMode = board?.scoring_mode === "net" ? "net" : "gross";
  const scoring = roundScoringFormat(board);
  const stableford = scoring === "stableford";
  // A Stableford board ranks on points, so the Net/Gross view doesn't apply.
  const mode = stableford ? boardMode : (modeChoice ?? boardMode);
  const renderCard = useCallback(
    (row: LeaderRow) => {
      const player = card?.participants.find((p) => p.account_id === row.id);
      if (!card || !player) return null;
      return (
        <View style={{ paddingHorizontal: spacing.md, paddingBottom: spacing.lg }}>
          <ScorecardCard card={card} player={player} holeNumbers={scorecardHoleNumbers(card)} onShare={() => void shareScorecard(card, player, roundId)} />
        </View>
      );
    },
    [card, roundId],
  );
  const rows = useMemo(() => (board ? rowsFromRound(board, profile?.id, mode) : []), [board, profile?.id, mode]);
  const updated = useUpdatedAgo(updatedAt);

  if (!round) {
    return (
      <RoleScreen workspace={workspace} activeTab="scoreboard" background="brand" statusBar="light" scroll={false}>
        <EventLeaderboard />
      </RoleScreen>
    );
  }

  const leader = rows.find((r) => r.position != null);
  const streak = birdieStreak(leader);
  const maxThru = rows.reduce((m, r) => Math.max(m, r.thru === "F" ? (board?.hole_count ?? 18) : Number(r.thru) || 0), 0);

  return (
    <RoleScreen workspace={workspace} activeTab="scoreboard" background="brand" statusBar="light" scroll={false}>
      <LeaderboardView
        renderCard={renderCard}
        hero={
          <LeaderboardHero
            eyebrow={`Leaderboard · ${stableford && !/stableford/i.test(round.format) ? "Stableford" : round.format}`}
            title={round.name}
            subtitle={`Thru ${maxThru}${round.source === "watch" ? " · From watch" : ""}`}
            live={live}
            updatedLabel={updated}
            refreshing={refreshing}
            onRefresh={() => void refresh()}
            onShare={() =>
              shareLeaderboard({
                title: `${round.name} · live leaderboard`,
                message: `Follow my round live · ${round.name}${
                  leader ? `\nLeader: ${leader.name} ${stableford ? `on ${pointsLabel(leader.points)} pts` : `at ${toParLabel(leader.total)}`}` : ""
                }`,
                url: roundFollowUrl(round.id),
              })
            }
          >
            {boardMode === "net" && !stableford ? (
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
          </LeaderboardHero>
        }
        rows={rows}
        loading={loading}
        refreshing={refreshing}
        error={error}
        onRefresh={() => void refresh()}
        viewKey={`${scoring}:${mode}`}
        scoring={scoring}
        emptyTitle="No scores yet"
        emptyHint="The leaderboard fills in as your group enters scores."
        below={
          leader && (stableford ? leader.points != null : leader.total != null) ? (
            <View
              style={{
                borderRadius: radius.xl,
                borderWidth: 1,
                borderColor: semantic.colors.borderLight,
                backgroundColor: semantic.colors.surface,
                padding: spacing.lgx,
                gap: spacing.smd,
              }}
            >
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: spacing.mdg }}>
                <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1, fontWeight: "800" }}>
                  Leading
                </Text>
                {streak >= 2 ? (
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 3, borderRadius: radius.sm, backgroundColor: semantic.colors.accentSoft, paddingHorizontal: spacing.smd, paddingVertical: 1 }}>
                    <Flame size={11} strokeWidth={2.6} color={semantic.colors.accentStrong} />
                    <Text variant="caption" style={{ fontSize: 10.5, fontWeight: "800", color: semantic.colors.accentStrong }}>
                      {streak} birdies in a row
                    </Text>
                  </View>
                ) : null}
              </View>
              <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" }}>
                <Text variant="heading" numberOfLines={1} style={{ flex: 1, color: semantic.colors.text }}>{leader.name}</Text>
                {stableford ? (
                  <Text font="display" style={{ fontSize: 26, fontWeight: "800", color: semantic.colors.text }}>
                    {pointsLabel(leader.points)} pts
                  </Text>
                ) : (
                  <Text font="display" style={{ fontSize: 26, fontWeight: "800", color: toParColor(leader.total) }}>
                    {toParLabel(leader.total)}
                  </Text>
                )}
              </View>
              <Text variant="caption" tone="textMuted">
                Thru {leader.thru}
                {stableford
                  ? ` · ${toParLabel(leader.total)} to par`
                  : leader.strokes != null
                    ? ` · ${leader.strokes} ${mode === "net" ? "net" : ""} strokes`.replace("  ", " ")
                    : ""}
                {" · Tap any player for their card"}
              </Text>
              {round.source === "watch" ? (
                <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                  <Watch size={11} strokeWidth={2.4} color={semantic.colors.textMuted} />
                  <Text variant="caption" tone="textMuted">Started from the watch</Text>
                </View>
              ) : null}
            </View>
          ) : null
        }
      />
    </RoleScreen>
  );
}
