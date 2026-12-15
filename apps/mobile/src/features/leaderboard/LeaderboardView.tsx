import React, { useCallback, useRef, useState } from "react";
import { LayoutAnimation, Platform, RefreshControl, ScrollView, UIManager, View } from "react-native";
import { Flag } from "lucide-react-native";
import { Text, useReduceMotion } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import { ColumnsHeader, ErrorBanner, SkeletonRows, YourPositionChip } from "./Chrome";
import { useMovement } from "./hooks";
import { pointsLabel, type LeaderRow, type ScoringFormat } from "./model";
import { LeaderRowView } from "./Row";

if (Platform.OS === "android" && UIManager.setLayoutAnimationEnabledExperimental) {
  UIManager.setLayoutAnimationEnabledExperimental(true);
}

export interface LeaderboardViewProps {
  /** Brand-coloured header (LeaderboardHero). */
  hero: React.ReactNode;
  rows: LeaderRow[];
  /** First load, nothing to show yet → skeleton rows. */
  loading: boolean;
  /** Pull-to-refresh / refresh button in flight. */
  refreshing: boolean;
  error: string | null;
  onRefresh: () => void;
  /** Changes when the view (round / mode) changes, so it isn't shown as movement. */
  viewKey: string;
  todayLabel?: string;
  /** Id of the first row below the cut line. */
  cutBeforeId?: string | null;
  emptyTitle: string;
  emptyHint?: string;
  /** Above the table (e.g. search). */
  above?: React.ReactNode;
  /** Below the table (e.g. leader highlight, live note). */
  below?: React.ReactNode;
  /** "stableford" boards show score to par and a points column. */
  scoring?: ScoringFormat;
  /** Full scorecard for an expanded row (falls back to the compact one). */
  renderCard?: (row: LeaderRow) => React.ReactNode;
}

/**
 * Professional leaderboard body used by the casual-round scoreboard and the
 * event leaderboard: pull-to-refresh, sticky column header, podium, movement
 * arrows, tap-to-expand scorecards, cut line, "jump to me" chip, skeleton,
 * error and empty states.
 */
export function LeaderboardView({
  hero,
  rows,
  loading,
  refreshing,
  error,
  onRefresh,
  viewKey,
  todayLabel,
  cutBeforeId,
  emptyTitle,
  emptyHint,
  above,
  below,
  scoring = "stroke",
  renderCard,
}: LeaderboardViewProps) {
  const stableford = scoring === "stableford";
  const reduceMotion = useReduceMotion();
  const moves = useMovement(rows, viewKey);
  const [expanded, setExpanded] = useState<string | null>(null);
  const scrollRef = useRef<ScrollView>(null);
  const bodyY = useRef(0);
  const rowY = useRef(new Map<string, number>());

  const toggle = useCallback(
    (id: string) => {
      if (!reduceMotion) {
        LayoutAnimation.configureNext({
          duration: 260,
          create: { type: "easeInEaseOut", property: "opacity" },
          update: { type: "spring", springDamping: 0.9 },
          delete: { type: "easeInEaseOut", property: "opacity" },
        });
      }
      setExpanded((cur) => (cur === id ? null : id));
    },
    [reduceMotion],
  );

  const me = rows.find((r) => r.isMe);
  const jumpToMe = () => {
    if (!me) return;
    const y = rowY.current.get(me.id);
    if (y == null) return;
    scrollRef.current?.scrollTo({ y: Math.max(0, bodyY.current + y - 60), animated: !reduceMotion });
    if (expanded !== me.id) toggle(me.id);
  };

  return (
    <View style={{ flex: 1 }}>
      <ScrollView
        ref={scrollRef}
        style={{ flex: 1, backgroundColor: semantic.colors.brand }}
        stickyHeaderIndices={[1]}
        contentContainerStyle={{ flexGrow: 1 }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={semantic.colors.textInverse}
            colors={[semantic.colors.brand]}
            progressBackgroundColor={semantic.colors.surface}
          />
        }
      >
        {hero}
        <View style={{ backgroundColor: semantic.colors.brand }}>
          <View style={{ borderTopLeftRadius: 28, borderTopRightRadius: 28, overflow: "hidden", backgroundColor: semantic.colors.background }}>
            {above ? <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lgx }}>{above}</View> : <View style={{ height: spacing.smd }} />}
            <ColumnsHeader
              todayLabel={stableford ? "To par" : todayLabel}
              totalLabel={stableford ? "Pts" : undefined}
            />
          </View>
        </View>
        <View
          style={{ flexGrow: 1, backgroundColor: semantic.colors.background, paddingBottom: 140 }}
          onLayout={(e) => {
            bodyY.current = e.nativeEvent.layout.y;
          }}
        >
          {error ? <ErrorBanner message={error} onRetry={onRefresh} /> : null}
          {loading && rows.length === 0 ? (
            <SkeletonRows />
          ) : rows.length === 0 ? (
            <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 * 2, paddingHorizontal: spacing.xl }}>
              <Flag size={28} strokeWidth={2.2} color={semantic.colors.textMuted} />
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textAlign: "center" }}>{emptyTitle}</Text>
              {emptyHint ? <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>{emptyHint}</Text> : null}
            </View>
          ) : (
            rows.map((r, i) => (
              <View
                key={r.id}
                onLayout={(e) => {
                  rowY.current.set(r.id, e.nativeEvent.layout.y);
                }}
                style={{ borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}
              >
                <LeaderRowView
                  row={r}
                  move={moves[r.id]}
                  expanded={expanded === r.id}
                  onToggle={toggle}
                  cutAbove={Boolean(cutBeforeId) && cutBeforeId === r.id}
                  scoring={scoring}
                  renderCard={renderCard}
                />
              </View>
            ))
          )}
          {below ? <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl }}>{below}</View> : null}
        </View>
      </ScrollView>
      {me && rows.length > 6 && me.position != null ? (
        <YourPositionChip
          positionLabel={me.positionLabel}
          total={me.total}
          valueLabel={stableford ? `${pointsLabel(me.points)} pts` : undefined}
          onPress={jumpToMe}
        />
      ) : null}
    </View>
  );
}
