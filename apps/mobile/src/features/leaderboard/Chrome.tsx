import React, { useEffect, useState } from "react";
import { ActivityIndicator, Animated, Easing, View, type LayoutChangeEvent } from "react-native";
import { RotateCw, Share2, TriangleAlert, UserRound } from "lucide-react-native";
import { Pressable, Text, useReduceMotion } from "@tyb/ui-native";
import { radius, semantic, spacing, springs } from "@tyb/tokens";
import { COLS } from "./Row";
import { toParLabel } from "./model";

/* ------------------------------------------------------------------ */
/* Hero header                                                         */
/* ------------------------------------------------------------------ */

function HeroButton({
  label,
  onPress,
  busy,
  children,
}: {
  label: string;
  onPress: () => void;
  busy?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ busy: Boolean(busy) }}
      hitSlop={8}
      onPress={onPress}
      pressScale={0.9}
      style={{
        width: 38,
        height: 38,
        borderRadius: radius.full,
        backgroundColor: "rgba(255,255,255,0.12)",
        borderWidth: 1,
        borderColor: "rgba(255,255,255,0.18)",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      {busy ? <ActivityIndicator size="small" color={semantic.colors.textInverse} /> : children}
    </Pressable>
  );
}

export interface LeaderboardHeroProps {
  eyebrow: string;
  title: string;
  subtitle?: string;
  live: boolean;
  updatedLabel?: string;
  refreshing: boolean;
  onRefresh: () => void;
  onShare?: () => void;
  children?: React.ReactNode;
}

export function LeaderboardHero({
  eyebrow,
  title,
  subtitle,
  live,
  updatedLabel,
  refreshing,
  onRefresh,
  onShare,
  children,
}: LeaderboardHeroProps) {
  return (
    <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl5, gap: spacing.mdg }}>
      <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.mdg }}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text variant="caption" tone="textInverseMuted" numberOfLines={1} style={{ fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.8 }}>
            {eyebrow}
          </Text>
          <Text variant="display" numberOfLines={2} style={{ color: semantic.colors.textInverse, fontSize: 22, marginTop: 2 }}>
            {title}
          </Text>
        </View>
        <HeroButton label="Refresh leaderboard" onPress={onRefresh} busy={refreshing}>
          <RotateCw size={16} strokeWidth={2.4} color={semantic.colors.textInverse} />
        </HeroButton>
        {onShare ? (
          <HeroButton label="Share live leaderboard" onPress={onShare}>
            <Share2 size={16} strokeWidth={2.4} color={semantic.colors.textInverse} />
          </HeroButton>
        ) : null}
      </View>
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, flexWrap: "wrap" }}>
        <LiveBadge live={live} />
        {subtitle ? (
          <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, fontWeight: "600" }} numberOfLines={1}>
            {subtitle}
          </Text>
        ) : null}
        {updatedLabel ? (
          <Text variant="caption" style={{ color: semantic.colors.textInverseMuted }}>{updatedLabel}</Text>
        ) : null}
      </View>
      {children}
    </View>
  );
}

function LiveBadge({ live }: { live: boolean }) {
  const reduceMotion = useReduceMotion();
  const [pulse] = useState(() => new Animated.Value(1));
  useEffect(() => {
    if (!live || reduceMotion) {
      pulse.setValue(1);
      return;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 0.35, duration: 900, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 1, duration: 900, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [live, reduceMotion, pulse]);
  return (
    <View
      accessibilityLabel={live ? "Live updates on" : "Refreshing periodically"}
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: 6,
        borderRadius: radius.sm,
        backgroundColor: live ? semantic.colors.danger : "rgba(255,255,255,0.14)",
        paddingHorizontal: spacing.smd,
        paddingVertical: 2,
      }}
    >
      <Animated.View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: semantic.colors.textInverse, opacity: pulse }} />
      <Text variant="caption" style={{ color: semantic.colors.textInverse, textTransform: "uppercase", letterSpacing: 0.8, fontWeight: "800" }}>
        {live ? "Live" : "Auto-refresh"}
      </Text>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Segmented control                                                   */
/* ------------------------------------------------------------------ */

export interface Segment<K extends string> {
  key: K;
  label: string;
}

/** Pill segmented control on the brand header; the selection indicator
 *  springs between segments from wherever it is. */
export function Segmented<K extends string>({
  segments,
  value,
  onChange,
  accessibilityLabel,
}: {
  segments: Segment<K>[];
  value: K;
  onChange: (k: K) => void;
  accessibilityLabel: string;
}) {
  const reduceMotion = useReduceMotion();
  const [layouts, setLayouts] = useState<Record<string, { x: number; width: number }>>({});
  const [x] = useState(() => new Animated.Value(0));
  const [w] = useState(() => new Animated.Value(0));
  const target = layouts[value];

  useEffect(() => {
    if (!target) return;
    if (reduceMotion) {
      x.setValue(target.x);
      w.setValue(target.width);
      return;
    }
    Animated.parallel([
      Animated.spring(x, { toValue: target.x, ...springs.snappy, useNativeDriver: false }),
      Animated.spring(w, { toValue: target.width, ...springs.snappy, useNativeDriver: false }),
    ]).start();
  }, [target, reduceMotion, x, w]);

  if (segments.length < 2) return null;
  return (
    <View
      accessibilityRole="tablist"
      accessibilityLabel={accessibilityLabel}
      style={{ flexDirection: "row", alignSelf: "flex-start", borderRadius: radius.full, backgroundColor: "rgba(0,0,0,0.18)", padding: 3 }}
    >
      {target ? (
        <Animated.View
          style={{ position: "absolute", top: 3, bottom: 3, left: x, width: w, borderRadius: radius.full, backgroundColor: semantic.colors.textInverse }}
        />
      ) : null}
      {segments.map((s) => {
        const active = s.key === value;
        return (
          <Pressable
            key={s.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(s.key)}
            pressScale={0.96}
            onLayout={(e: LayoutChangeEvent) => {
              const { x: lx, width } = e.nativeEvent.layout;
              setLayouts((prev) =>
                prev[s.key]?.x === lx && prev[s.key]?.width === width ? prev : { ...prev, [s.key]: { x: lx, width } },
              );
            }}
            style={{
              paddingHorizontal: spacing.lg,
              paddingVertical: spacing.sm,
              borderRadius: radius.full,
              backgroundColor: !target && active ? semantic.colors.textInverse : "transparent",
            }}
          >
            <Text variant="caption" style={{ fontWeight: "800", color: active ? semantic.colors.brand : semantic.colors.textInverse }}>
              {s.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Sticky column header                                                */
/* ------------------------------------------------------------------ */

export function ColumnsHeader({ todayLabel = "Today", totalLabel = "Total" }: { todayLabel?: string; totalLabel?: string }) {
  const cap = { textTransform: "uppercase" as const, letterSpacing: 0.8, fontWeight: "800" as const, fontSize: 10 };
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.smd,
        paddingHorizontal: spacing.lgx + 3,
        paddingVertical: spacing.mdg,
        backgroundColor: semantic.colors.background,
        borderBottomWidth: 1,
        borderBottomColor: semantic.colors.borderLight,
      }}
    >
      <Text variant="caption" tone="textMuted" style={[cap, { width: COLS.pos }]}>Pos</Text>
      <Text variant="caption" tone="textMuted" style={[cap, { flex: 1 }]}>Player</Text>
      <Text variant="caption" tone="textMuted" style={[cap, { width: COLS.today, textAlign: "right" }]}>{todayLabel}</Text>
      <Text variant="caption" tone="textMuted" style={[cap, { width: COLS.thru, textAlign: "right" }]}>Thru</Text>
      <Text variant="caption" tone="textMuted" numberOfLines={1} style={[cap, { width: COLS.total, textAlign: "right", paddingRight: 14 }]}>{totalLabel}</Text>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Loading / error / empty                                             */
/* ------------------------------------------------------------------ */

export function SkeletonRows({ count = 6 }: { count?: number }) {
  const reduceMotion = useReduceMotion();
  const [pulse] = useState(() => new Animated.Value(0.55));
  useEffect(() => {
    if (reduceMotion) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 700, useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0.55, duration: 700, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [reduceMotion, pulse]);
  const bar = (width: number | `${number}%`, height = 10) => (
    <View style={{ width, height, borderRadius: radius.sm, backgroundColor: semantic.colors.borderLight }} />
  );
  return (
    <Animated.View accessibilityLabel="Loading leaderboard" style={{ opacity: pulse }}>
      {Array.from({ length: count }).map((_, i) => (
        <View
          key={i}
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: spacing.mdg,
            paddingHorizontal: spacing.lgx + 3,
            paddingVertical: spacing.lg,
            borderTopWidth: i === 0 ? 0 : 1,
            borderTopColor: semantic.colors.borderLight,
          }}
        >
          {bar(22, 14)}
          <View style={{ width: 30, height: 30, borderRadius: 15, backgroundColor: semantic.colors.borderLight }} />
          <View style={{ flex: 1, gap: 6 }}>
            {bar("60%", 11)}
            {bar("35%", 8)}
          </View>
          {bar(28, 14)}
          {bar(20, 10)}
          {bar(32, 16)}
        </View>
      ))}
    </Animated.View>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <View
      accessibilityRole="alert"
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.mdg,
        margin: spacing.lgx,
        padding: spacing.lg,
        borderRadius: radius.xl,
        backgroundColor: semantic.colors.dangerSoft,
      }}
    >
      <TriangleAlert size={16} strokeWidth={2.4} color={semantic.colors.danger} />
      <Text variant="caption" style={{ flex: 1, color: semantic.colors.danger, fontWeight: "600" }}>{message}</Text>
      <Pressable accessibilityRole="button" onPress={onRetry} hitSlop={8} style={{ paddingHorizontal: spacing.mdg, paddingVertical: spacing.xs }}>
        <Text variant="caption" style={{ color: semantic.colors.danger, fontWeight: "800" }}>Retry</Text>
      </Pressable>
    </View>
  );
}

/** Floating "You · T4 · -2" chip that jumps to the signed-in player's row. */
export function YourPositionChip({
  positionLabel,
  total,
  valueLabel,
  onPress,
}: {
  positionLabel: string;
  total: number | null;
  /** Overrides the to-par label, e.g. "34 pts" on a Stableford board. */
  valueLabel?: string;
  onPress: () => void;
}) {
  const value = valueLabel ?? toParLabel(total);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Your position ${positionLabel}, ${value}. Jump to your row`}
      onPress={onPress}
      style={{
        position: "absolute",
        right: spacing.xl,
        bottom: 112,
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.smd,
        borderRadius: radius.full,
        backgroundColor: semantic.colors.brand,
        paddingHorizontal: spacing.lg,
        paddingVertical: spacing.mdg,
        shadowColor: "#000",
        shadowOpacity: 0.2,
        shadowRadius: 10,
        shadowOffset: { width: 0, height: 4 },
        elevation: 6,
      }}
    >
      <UserRound size={14} strokeWidth={2.6} color={semantic.colors.textInverse} />
      <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "800" }}>
        You · {positionLabel} · {value}
      </Text>
    </Pressable>
  );
}
