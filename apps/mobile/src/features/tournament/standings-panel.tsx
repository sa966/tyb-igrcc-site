import React, { useCallback, useState } from "react";
import { LayoutAnimation, ScrollView, View } from "react-native";
import { Radio, Search } from "lucide-react-native";
import { Field, Pressable, Text, useReduceMotion } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { rowsFromScoreboard } from "../leaderboard/adapters";
import { ColumnsHeader, ErrorBanner, SkeletonRows } from "../leaderboard/Chrome";
import { useMovement, useUpdatedAgo } from "../leaderboard/hooks";
import { LeaderRowView } from "../leaderboard/Row";
import { tournamentStatusLabel } from "../../lib/labels";
import type { UseStandingsResult } from "./use-standings";

export interface StandingsPanelProps extends UseStandingsResult {
  /** Compact mode trims padding for embedding in a bottom sheet. */
  compact?: boolean;
}

/**
 * Embeddable tournament standings (the dashboard's livescore sheet), built
 * from the same row + hole-by-hole scorecard as the full leaderboards. The
 * full-screen surfaces use `features/leaderboard/EventBoard`.
 */
export function StandingsPanel({ compact = false, ...s }: StandingsPanelProps) {
  const { profile } = useAuth();
  const reduceMotion = useReduceMotion();
  const [expanded, setExpanded] = useState<string | null>(null);
  const { board, entries, filtered, roundFilter, cutIndex } = s;
  const searching = s.query.trim().length > 0;
  const meId = profile?.id;

  const cutIds = cutIndex == null ? null : new Set(entries.slice(cutIndex).map((e) => e.account_id));
  const boardMode = entries[0]?.scoring_mode === "net" ? "net" : "gross";
  const rows = board
    ? rowsFromScoreboard({
        board,
        entries: filtered,
        roundNumber: roundFilter,
        mode: boardMode,
        meId,
        cutIds: roundFilter == null ? cutIds : null,
      })
    : [];
  const moves = useMovement(rows, `${s.roundFilter ?? "all"}:${s.query}`);
  const updated = useUpdatedAgo(s.updatedAt);
  const cutBeforeId = !searching && s.roundFilter == null ? rows.find((r) => r.isCut)?.id ?? null : null;

  const toggle = useCallback(
    (id: string) => {
      if (!reduceMotion) LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
      setExpanded((cur) => (cur === id ? null : id));
    },
    [reduceMotion],
  );

  return (
    <View style={{ gap: spacing.lg }}>
      {s.currentRound ? (
        <Text variant="caption" tone="textMuted" style={{ fontWeight: "700" }}>
          {s.currentRound.name?.trim() || `Round ${s.currentRound.round_number}`}
          {s.totalRounds > 1 ? ` · ${s.currentRound.round_number} of ${s.totalRounds}` : ""}
          {s.currentRound.is_complete ? " · Complete" : " · In progress"}
        </Text>
      ) : s.tournamentStatus ? (
        <Text variant="caption" tone="textMuted" style={{ fontWeight: "700" }}>
          {tournamentStatusLabel(s.tournamentStatus)}
        </Text>
      ) : null}
      <Field
        icon={Search}
        value={s.query}
        onChangeText={s.setQuery}
        placeholder="Search player or Membership ID"
        autoCapitalize="none"
        autoCorrect={false}
        returnKeyType="search"
        clearButtonMode="while-editing"
        containerStyle={{ marginTop: compact ? 0 : spacing.mdg }}
      />

      {s.rounds.length > 1 ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd }}>
          <RoundChip label="Overall" active={s.roundFilter === null} onPress={() => s.setRoundFilter(null)} />
          {[...s.rounds]
            .sort((a, b) => a.round_number - b.round_number)
            .map((r) => (
              <RoundChip
                key={r.id}
                label={`R${r.round_number}`}
                active={s.roundFilter === r.round_number}
                onPress={() => s.setRoundFilter(r.round_number)}
              />
            ))}
        </ScrollView>
      ) : null}

      <View
        style={{
          borderRadius: radius.xl,
          borderWidth: 1,
          borderColor: semantic.colors.borderLight,
          backgroundColor: semantic.colors.surface,
          overflow: "hidden",
        }}
      >
        <ColumnsHeader todayLabel={s.roundFilter != null ? `R${s.roundFilter}` : "Today"} />
        {s.error ? <ErrorBanner message={s.error} onRetry={() => void s.refresh()} /> : null}
        {s.loading && rows.length === 0 ? (
          <SkeletonRows count={5} />
        ) : rows.length === 0 ? (
          <Text variant="body" tone="textMuted" style={{ textAlign: "center", padding: spacing.xl }}>
            {searching ? `No player matches “${s.query.trim()}”.` : "No scores posted yet. Standings appear once scorers submit a card."}
          </Text>
        ) : (
          rows.map((r, i) => (
            <View key={r.id} style={{ borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}>
              <LeaderRowView row={r} move={moves[r.id]} expanded={expanded === r.id} onToggle={toggle} cutAbove={cutBeforeId === r.id} />
            </View>
          ))
        )}
      </View>

      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs }}>
        <Radio size={10} strokeWidth={2.6} color={s.live ? semantic.colors.accent : semantic.colors.textMuted} />
        <Text variant="caption" tone="textMuted" style={{ flex: 1 }}>
          {s.live ? "Live — updating as scorers post" : "Refreshing every 30s"}
          {updated ? ` · ${updated}` : ""}
        </Text>
        <Pressable accessibilityRole="button" onPress={() => void s.refresh()} hitSlop={8} disabled={s.refreshing}>
          <Text variant="caption" style={{ fontWeight: "800", color: semantic.colors.brand }}>
            {s.refreshing ? "Refreshing…" : "Refresh"}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

function RoundChip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={{
        borderRadius: radius.full,
        borderWidth: 1,
        borderColor: active ? semantic.colors.brand : semantic.colors.borderLight,
        backgroundColor: active ? semantic.colors.brand : semantic.colors.surface,
        paddingHorizontal: spacing.mdg,
        paddingVertical: spacing.sm,
      }}
    >
      <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>
        {label}
      </Text>
    </Pressable>
  );
}
