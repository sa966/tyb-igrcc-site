import React, { memo, useEffect, useState } from "react";
import { Animated, View } from "react-native";
import { ChevronDown, ChevronUp, Minus } from "lucide-react-native";
import { Avatar, Pressable, Text, useReduceMotion } from "@tyb/ui-native";
import { palette, radius, semantic, spacing } from "@tyb/tokens";
import { pointsLabel, toParColor, toParLabel, type LeaderRow, type ScoringFormat } from "./model";
import { Scorecard } from "./Scorecard";

/** Column widths shared by the sticky header and every row. */
export const COLS = { pos: 40, today: 44, thru: 34, total: 56 } as const;

const PODIUM = [
  { bg: "#F4E3B5", fg: "#8A6410" }, // gold
  { bg: "#E6E8EA", fg: "#4D565E" }, // silver
  { bg: "#F1D9C4", fg: "#8B4A1C" }, // bronze
];

function MoveBadge({ move }: { move: number | undefined }) {
  const reduceMotion = useReduceMotion();
  const [anim] = useState(() => new Animated.Value(0));
  useEffect(() => {
    if (!move) {
      anim.setValue(0);
      return;
    }
    anim.setValue(0);
    Animated.spring(anim, { toValue: 1, stiffness: 320, damping: 26, mass: 1, useNativeDriver: true }).start();
  }, [move, anim]);
  if (!move) return null;
  const up = move > 0;
  const translateY = reduceMotion ? 0 : anim.interpolate({ inputRange: [0, 1], outputRange: [up ? 6 : -6, 0] });
  return (
    <Animated.View
      accessibilityLabel={`${up ? "Up" : "Down"} ${Math.abs(move)} place${Math.abs(move) === 1 ? "" : "s"}`}
      style={{ flexDirection: "row", alignItems: "center", opacity: anim, transform: [{ translateY }] }}
    >
      {up ? (
        <ChevronUp size={11} strokeWidth={3} color={semantic.colors.brand} />
      ) : (
        <ChevronDown size={11} strokeWidth={3} color={semantic.colors.danger} />
      )}
      <Text variant="caption" style={{ fontSize: 9.5, fontWeight: "800", color: up ? semantic.colors.brand : semantic.colors.danger }}>
        {Math.abs(move)}
      </Text>
    </Animated.View>
  );
}

export interface LeaderRowViewProps {
  row: LeaderRow;
  move?: number;
  expanded: boolean;
  onToggle: (id: string) => void;
  /** Draw the cut line above this row. */
  cutAbove?: boolean;
  /** "stableford": the Today column shows score to par and Total shows
   *  points (the board ranks on them). */
  scoring?: ScoringFormat;
  /** Full scorecard to show when expanded (falls back to the compact one). */
  renderCard?: (row: LeaderRow) => React.ReactNode;
}

/** One leaderboard line: position (+movement), player, Today, Thru, Total.
 *  Tapping opens the hole-by-hole card underneath. */
export const LeaderRowView = memo(function LeaderRowView({ row, move, expanded, onToggle, cutAbove, scoring = "stroke", renderCard }: LeaderRowViewProps) {
  const stableford = scoring === "stableford";
  const ranked = stableford ? row.points != null : row.total != null;
  const podium = row.position != null && row.position <= 3 && ranked ? PODIUM[row.position - 1] : null;
  const todayValue = stableford ? row.total : row.today;
  const hasCard = row.holes.some((h) => h.strokes != null);
  return (
    <View
      style={{
        backgroundColor: row.isMe ? palette.fairway[50] : row.isCut ? semantic.colors.surfaceMuted : semantic.colors.surface,
      }}
    >
      {cutAbove ? (
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, paddingHorizontal: spacing.lgx, paddingVertical: spacing.xs }}>
          <View style={{ flex: 1, height: 1.5, backgroundColor: semantic.colors.danger, opacity: 0.6 }} />
          <Text variant="caption" style={{ fontSize: 10, fontWeight: "800", color: semantic.colors.danger, letterSpacing: 0.6 }}>PROJECTED CUT</Text>
          <View style={{ flex: 1, height: 1.5, backgroundColor: semantic.colors.danger, opacity: 0.6 }} />
        </View>
      ) : null}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={
          stableford
            ? `${row.positionLabel === "–" ? "No position" : `Position ${row.positionLabel}`}, ${row.name}, ${pointsLabel(row.points)} points, thru ${row.thru}, ${toParLabel(row.total)} to par`
            : `${row.positionLabel === "–" ? "No position" : `Position ${row.positionLabel}`}, ${row.name}, today ${toParLabel(row.today)}, thru ${row.thru}, total ${toParLabel(row.total)}`
        }
        accessibilityState={{ expanded, disabled: !hasCard }}
        accessibilityHint={hasCard ? "Shows the hole-by-hole scorecard" : undefined}
        disabled={!hasCard}
        pressScale={0.99}
        onPress={() => onToggle(row.id)}
        style={{
          flexDirection: "row",
          alignItems: "center",
          paddingHorizontal: spacing.lgx,
          paddingVertical: spacing.mdg,
          gap: spacing.smd,
          borderLeftWidth: 3,
          borderLeftColor: row.isMe ? semantic.colors.brand : "transparent",
        }}
      >
        <View style={{ width: COLS.pos, alignItems: "flex-start", gap: 1 }}>
          {podium ? (
            <View style={{ minWidth: 26, height: 22, paddingHorizontal: 4, borderRadius: radius.sm, backgroundColor: podium.bg, alignItems: "center", justifyContent: "center" }}>
              <Text font="display" style={{ fontSize: 12.5, fontWeight: "800", color: podium.fg }}>{row.positionLabel}</Text>
            </View>
          ) : (
            <Text font="display" style={{ fontSize: 13, fontWeight: "800", color: row.position == null ? semantic.colors.textMuted : semantic.colors.text }}>
              {row.positionLabel}
            </Text>
          )}
          <MoveBadge move={move} />
        </View>

        <View style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.mdg, minWidth: 0 }}>
          <Avatar name={row.name} source={row.avatarUrl} size={30} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text variant="body" numberOfLines={1} style={{ fontWeight: "700", color: semantic.colors.text }}>
              {row.name}
              {row.isMe ? <Text variant="caption" tone="brand" style={{ fontWeight: "800" }}>  YOU</Text> : null}
            </Text>
            <Text variant="caption" tone="textMuted" numberOfLines={1}>
              {[row.sub, row.strokes != null ? `${row.strokes} strokes` : ""].filter(Boolean).join(" · ") || " "}
            </Text>
          </View>
        </View>

        <Text font="display" style={{ width: COLS.today, textAlign: "right", fontSize: 14, fontWeight: "700", color: toParColor(todayValue) }}>
          {toParLabel(todayValue)}
        </Text>
        <Text variant="caption" style={{ width: COLS.thru, textAlign: "right", fontWeight: "700", color: row.thru === "F" ? semantic.colors.text : semantic.colors.textMuted }}>
          {row.thru}
        </Text>
        <View style={{ width: COLS.total, flexDirection: "row", alignItems: "center", justifyContent: "flex-end", gap: 2 }}>
          {stableford ? (
            <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: row.points == null ? semantic.colors.textMuted : semantic.colors.text }}>
              {pointsLabel(row.points)}
            </Text>
          ) : (
            <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: toParColor(row.total) }}>
              {toParLabel(row.total)}
            </Text>
          )}
          {hasCard ? (
            expanded ? (
              <ChevronUp size={12} strokeWidth={2.6} color={semantic.colors.textMuted} />
            ) : (
              <ChevronDown size={12} strokeWidth={2.6} color={semantic.colors.textMuted} />
            )
          ) : (
            <Minus size={12} strokeWidth={2.6} color="transparent" />
          )}
        </View>
      </Pressable>
      {expanded && hasCard ? (renderCard?.(row) ?? <Scorecard holes={row.holes} showPoints={stableford} />) : null}
    </View>
  );
});
