import React, { useEffect, useMemo, useState } from "react";
import { Keyboard, ScrollView, TextInput, View } from "react-native";
import Animated, { useAnimatedStyle, useSharedValue, withSequence, withSpring, withTiming } from "react-native-reanimated";
import { ChevronLeft, ChevronRight, Check, Lock, Search, X } from "lucide-react-native";
import {
  Avatar,
  GlassButton,
  Pressable,
  ScoreText,
  Text,
  haptic,
  scoreVsPar,
  toParLabel,
  useReduceMotion,
} from "@tyb/ui-native";
import { controls, fontSize, fontWeights, radius, semantic, spacing, trackingFor, wideTrackingFor } from "@tyb/tokens";
import { Crossfade } from "../marshal/motion";

/** Score keys shown as big tiles; higher scores open the +/- stepper. */
const TILE_MAX = 12;
/** Highest stroke count the "20+" stepper reaches. */
const SCORE_CEILING = 99;
/** The "20+" expander sets this, matching the golfer live-scoring range. */
const PLUS_SCORE = 20;

/** Shorter than the shared score tile so 12 keys, 20+/Clear and Prev/Next fit one screen. */
const SCORE_TILE_HEIGHT = 52;

const tabular = { fontVariant: ["tabular-nums" as const] };

export interface PanelPlayer {
  id: string;
  name: string;
  /** Tournament draw: tee-off time and group position (Player 1-4). */
  teeTime?: string | null;
  position?: number | null;
}

export interface HoleScoringPanelProps {
  players: PanelPlayer[];
  /** Every hole of the round, in order (1..holesPerRound). */
  holes: number[];
  parFor: (hole: number) => number | undefined;
  valueFor: (playerId: string, hole: number) => number;
  onChange: (playerId: string, hole: number, strokes: number) => void;
  currentId: string;
  onSelectPlayer: (id: string) => void;
  hole: number;
  onSelectHole: (hole: number) => void;
  /** When non-empty, only these holes may be scored. Others are shown but
   *  grayed, disabled and locked. Empty/undefined means all holes. */
  allowedHoles?: number[];
  disabled?: boolean;
  /** Mono eyebrow: "<TOURNAMENT> · ROUND n". */
  eyebrow: string;
  /** Back affordance in the green hero. */
  onBack: () => void;
  backLabel?: string;
  /** Banner (save error / message) rendered at the top of the cream body. */
  notice?: React.ReactNode;
  /** Called when the scorer moves to another golfer (Prev / Next / search): the
   *  score just entered should be sent right then, not after a delay. */
  onCommit?: () => void;
  /** Extra action in the hero's top row, after the scored counter (e.g. a
   *  round-options menu). */
  headerRight?: React.ReactNode;
  /** Extra content under the current player's name/progress (e.g. the player's
   *  Stableford points, or their running score to par). */
  currentExtra?: React.ReactNode;
}

/**
 * The "hole station" — a single-hole-focused scoring surface for marshals and
 * officials. A green hero (hole number, par, scored counter, hole lock), a hole
 * strip that grays out locked holes, the current player, a big score-key grid,
 * explicit Previous/Next player navigation, and a per-player progress row.
 * Entering a score records it and leaves the marshal on the current player so
 * they can confirm it saved before moving on — advancing between players is
 * always manual (the nav buttons or a progress chip), never automatic.
 */
export function HoleScoringPanel({
  players,
  holes,
  parFor,
  valueFor,
  onChange,
  currentId,
  onSelectPlayer,
  hole,
  onSelectHole,
  allowedHoles,
  disabled,
  eyebrow,
  onBack,
  backLabel = "Back",
  notice,
  onCommit,
  headerRight,
  currentExtra,
}: HoleScoringPanelProps) {
  const current = players.find((p) => p.id === currentId) ?? players[0];
  const par = parFor(hole);
  const [query, setQuery] = useState("");
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? players.filter((p) => p.name.toLowerCase().includes(q)).slice(0, 6) : [];
  }, [players, query]);

  const restricted = (allowedHoles?.length ?? 0) > 0;
  const allowedSet = useMemo(() => new Set(allowedHoles ?? []), [allowedHoles]);
  // The current hole is always treated as allowed (the screens force the
  // selected hole into the scope), so a marshal never gets stranded.
  const isAllowed = (h: number) => !restricted || allowedSet.has(h) || h === hole;

  // Holes this scorer can count toward the player's "thru" — their scope when
  // restricted, otherwise the whole round.
  const countableHoles = useMemo(
    () => (restricted ? holes.filter((h) => allowedSet.has(h)) : holes),
    [holes, restricted, allowedSet],
  );

  // Keep the selected hole inside the allowed set (e.g. after the scope loads).
  useEffect(() => {
    if (restricted && !allowedSet.has(hole)) {
      const first = holes.find((h) => allowedSet.has(h));
      if (first != null && first !== hole) onSelectHole(first);
    }
  }, [restricted, allowedSet, hole, holes, onSelectHole]);

  if (!current) return null;

  const scoredOnHole = players.filter((p) => valueFor(p.id, hole) > 0).length;
  const holeComplete = scoredOnHole === players.length && players.length > 0;
  const currentIndex = players.findIndex((p) => p.id === current.id);
  const thru = countableHoles.filter((h) => valueFor(current.id, h) > 0).length;
  const currentValue = valueFor(current.id, hole) || 0;
  const vsPar = currentValue > 0 && par != null ? scoreVsPar(currentValue, par) : null;

  function enter(n: number) {
    if (disabled) return;
    onChange(current.id, hole, n);
    if (n <= 0) {
      haptic.tapTick();
      return;
    }
    // Record and stay put: the marshal confirms the score saved and then moves
    // between players manually (nav buttons or a progress chip). A completed hole
    // still gets a success cue.
    const everyoneScored = players.every((p) => (p.id === current.id ? n > 0 : valueFor(p.id, hole) > 0));
    haptic[everyoneScored ? "success" : "tapTick"]();
  }

  const goToPlayer = (delta: number) => {
    const next = players[currentIndex + delta];
    if (!next) return;
    // Save and move on: the score just entered goes to the API now so the live
    // scoreboard updates straight away.
    onCommit?.();
    onSelectPlayer(next.id);
  };

  return (
    <View style={{ flex: 1 }}>
      {/* ───── GREEN HERO (kept short so the whole score pad fits on one screen) ───── */}
      <View style={{ backgroundColor: semantic.colors.brand, paddingHorizontal: spacing.xl, paddingTop: spacing.md, paddingBottom: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          <GlassButton onPress={onBack} accessibilityLabel={backLabel} />
          <View style={{ flex: 1 }}>
            <Text
              variant="eyebrow"
              font="display"
              numberOfLines={1}
              style={{ color: semantic.colors.textInverseSoft, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm) }}
            >
              {eyebrow}
            </Text>
          </View>
          <ScoredCounter scored={scoredOnHole} total={players.length} complete={holeComplete} />
          {headerRight}
        </View>

        <View style={{ flexDirection: "row", alignItems: "flex-end", gap: spacing.lg, marginTop: spacing.smd }}>
          <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: fontSize.sm, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm), opacity: 0.7, marginBottom: spacing.md }}>
            Hole
          </Text>
          <Text
            font="display"
            accessibilityLabel={`Hole ${hole}`}
            style={{ color: semantic.colors.textInverse, fontSize: fontSize.xl8, fontWeight: fontWeights.regular, letterSpacing: trackingFor(fontSize.xl8), lineHeight: fontSize.xl8, ...tabular }}
          >
            {hole}
          </Text>
          <Text style={{ color: semantic.colors.accent, fontStyle: "italic", fontSize: fontSize.xl4, fontWeight: fontWeights.regular, marginBottom: spacing.md, flex: 1 }}>
            par {par ?? "—"}
          </Text>
          {restricted ? (
            <View
              style={{
                flexDirection: "row",
                alignItems: "center",
                gap: spacing.xs,
                backgroundColor: semantic.colors.inverseGlass,
                paddingHorizontal: spacing.mdg,
                paddingVertical: spacing.xs,
                borderRadius: radius.full,
              }}
            >
              <Lock size={12} strokeWidth={2.6} color={semantic.colors.accentSoft} />
              <Text variant="eyebrow" font="display" style={{ color: semantic.colors.accentSoft, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm) }}>
                Your holes
              </Text>
            </View>
          ) : null}
        </View>

        {/* ───── HOLE STRIP ───── */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ gap: spacing.smd, paddingTop: spacing.lg }}
        >
          {holes.map((h) => (
            <HolePill
              key={h}
              hole={h}
              current={h === hole}
              locked={restricted && !isAllowed(h)}
              onPress={() => onSelectHole(h)}
            />
          ))}
        </ScrollView>
      </View>

      {/* ───── CREAM BODY ───── */}
      <ScrollView
        style={{ flex: 1, backgroundColor: semantic.colors.background, borderTopLeftRadius: radius.xl4, borderTopRightRadius: radius.xl4 }}
        contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl, gap: spacing.mdg }}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
      >
        {notice}

        {/* Find a golfer by name */}
        <View style={{ gap: spacing.xs }}>
          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              gap: spacing.smd,
              minHeight: controls.listTile,
              paddingHorizontal: spacing.lg,
              borderRadius: radius.xl,
              backgroundColor: semantic.colors.surface,
              borderWidth: 2,
              borderColor: semantic.colors.borderLight,
            }}
          >
            <Search size={18} strokeWidth={2.4} color={semantic.colors.textMuted} />
            <TextInput
              value={query}
              onChangeText={setQuery}
              placeholder="Search player to score"
              placeholderTextColor={semantic.colors.textMuted}
              accessibilityLabel="Search player to record score for"
              autoCorrect={false}
              autoCapitalize="none"
              returnKeyType="search"
              style={{ flex: 1, color: semantic.colors.text, fontSize: fontSize.xl, paddingVertical: spacing.sm }}
            />
            {query ? (
              <Pressable accessibilityRole="button" accessibilityLabel="Clear search" onPress={() => setQuery("")} hitSlop={spacing.md}>
                <X size={18} strokeWidth={2.4} color={semantic.colors.textMuted} />
              </Pressable>
            ) : null}
          </View>
          {query.trim() ? (
            matches.length > 0 ? (
              <View style={{ borderRadius: radius.xl, backgroundColor: semantic.colors.surface, borderWidth: 1, borderColor: semantic.colors.borderLight, overflow: "hidden" }}>
                {matches.map((p) => (
                  <Pressable
                    key={p.id}
                    accessibilityRole="button"
                    accessibilityLabel={`Score ${p.name}`}
                    onPress={() => {
                      onCommit?.();
                      onSelectPlayer(p.id);
                      setQuery("");
                      Keyboard.dismiss();
                    }}
                    style={{ flexDirection: "row", alignItems: "center", gap: spacing.lg, paddingHorizontal: spacing.lg, paddingVertical: spacing.md }}
                  >
                    <Avatar name={p.name} size={32} />
                    <View style={{ flex: 1 }}>
                      <Text variant="body" style={{ color: semantic.colors.text }} numberOfLines={1}>{p.name}</Text>
                      {p.teeTime || p.position != null ? (
                        <Text variant="caption" tone="textMuted" numberOfLines={1}>
                          {[p.teeTime, p.position != null ? `Player ${p.position}` : ""].filter(Boolean).join(" · ")}
                        </Text>
                      ) : null}
                    </View>
                    {valueFor(p.id, hole) > 0 ? <Check size={16} strokeWidth={3} color={semantic.colors.brand} /> : null}
                  </Pressable>
                ))}
              </View>
            ) : (
              <Text variant="caption" tone="textMuted" style={{ paddingHorizontal: spacing.sm }}>No golfer matches “{query.trim()}”.</Text>
            )
          ) : null}
        </View>

        {/* Current player row */}
        <Crossfade trigger={current.id}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lg }}>
            <Avatar name={current.name} size={controls.listTile} />
            <View style={{ flex: 1, gap: spacing.xs }}>
              <Text variant="heading" style={{ color: semantic.colors.text, fontWeight: fontWeights.medium, letterSpacing: trackingFor(fontSize.xl4) }} numberOfLines={1}>
                {current.name}
              </Text>
              <Text variant="eyebrow" font="display" style={{ color: semantic.colors.textMuted, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm) }}>
                Player {currentIndex + 1} of {players.length} · Thru {thru}
              </Text>
              {current.teeTime || current.position != null ? (
                <Text variant="eyebrow" font="display" style={{ color: semantic.colors.brand, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm) }}>
                  {[current.teeTime, current.position != null ? `Player ${current.position}` : ""].filter(Boolean).join(" · ")}
                </Text>
              ) : null}
              {currentExtra}
            </View>
            <ParReadout value={currentValue} vsPar={vsPar} />
          </View>
        </Crossfade>

        {/* Score key grid */}
        <ScoreGrid value={currentValue} par={par} disabled={disabled} onEnter={enter} />

        {/* Manual player navigation — advancing between players is never automatic */}
        {players.length > 1 ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
            <PlayerNavButton dir={-1} label="Previous player" disabled={currentIndex <= 0} onPress={() => goToPlayer(-1)} />
            <PlayerNavButton dir={1} label="Next player" disabled={currentIndex >= players.length - 1} onPress={() => goToPlayer(1)} />
          </View>
        ) : null}
      </ScrollView>
    </View>
  );
}

function ScoreGrid({ value, par, disabled, onEnter }: { value: number; par: number | undefined; disabled?: boolean; onEnter: (n: number) => void }) {
  const [moreOpen, setMoreOpen] = React.useState(false);
  const showStepper = value > TILE_MAX || (moreOpen && value >= PLUS_SCORE - 1);
  const tiles = Array.from({ length: TILE_MAX }, (_, i) => i + 1);
  const rows: number[][] = [];
  for (let i = 0; i < tiles.length; i += 4) rows.push(tiles.slice(i, i + 4));

  return (
    <View style={{ gap: spacing.sm }}>
      {rows.map((row, ri) => (
        <View key={ri} style={{ flexDirection: "row", gap: spacing.sm }}>
          {row.map((n) => (
            <ScoreTile
              key={n}
              label={String(n)}
              selected={n === value}
              par={par}
              strokes={n}
              disabled={disabled}
              onPress={() => {
                setMoreOpen(false);
                onEnter(n);
              }}
            />
          ))}
        </View>
      ))}
      <View style={{ flexDirection: "row", gap: spacing.smd }}>
        <ScoreTile
          label={value > TILE_MAX ? String(value) : `${PLUS_SCORE}+`}
          selected={value > TILE_MAX}
          par={par}
          strokes={value > TILE_MAX ? value : PLUS_SCORE}
          disabled={disabled}
          onPress={() => {
            setMoreOpen(true);
            if (value < PLUS_SCORE) onEnter(PLUS_SCORE);
          }}
        />
        <ClearTile
          disabled={disabled || value <= 0}
          onPress={() => {
            setMoreOpen(false);
            onEnter(0);
          }}
        />
        <View style={{ flex: 2 }} />
      </View>
      {showStepper ? (
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.xl, marginTop: spacing.xs }}>
          <StepperButton label="Decrease score" dir={-1} disabled={disabled} onPress={() => value > 1 && onEnter(value - 1)} />
          <Text font="display" style={{ fontSize: fontSize.xl5, fontWeight: fontWeights.bold, color: semantic.colors.text, minWidth: controls.stepperCtrl.sm, textAlign: "center", ...tabular }}>
            {value || PLUS_SCORE}
          </Text>
          <StepperButton label="Increase score" dir={1} disabled={disabled} onPress={() => onEnter(Math.min(SCORE_CEILING, Math.max(value, PLUS_SCORE - 1) + 1))} />
        </View>
      ) : null}
    </View>
  );
}

function ScoreTile({ label, selected, par, strokes, disabled, onPress }: { label: string; selected: boolean; par: number | undefined; strokes: number; disabled?: boolean; onPress: () => void }) {
  const reduce = useReduceMotion();
  const cue = par != null ? scoreVsPar(strokes, par) : null;
  const scale = useSharedValue(1);
  useEffect(() => {
    if (reduce || !selected) return;
    scale.value = withSequence(withTiming(0.9, { duration: 70 }), withSpring(1, { damping: 10, stiffness: 320, mass: 0.7 }));
  }, [selected, reduce, scale]);
  const animated = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  const cueColor = selected ? semantic.colors.accentSoft : cue?.color ?? semantic.colors.textMuted;
  return (
    <Animated.View style={[{ flex: 1 }, animated]}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ selected, disabled: Boolean(disabled) }}
        accessibilityLabel={`${label} strokes${cue ? `, ${cue.label}` : ""}`}
        disabled={disabled}
        onPress={onPress}
        pressScale={0.95}
        haptic={false}
        style={({ pressed }) => ({
          minHeight: SCORE_TILE_HEIGHT,
          borderRadius: radius.xl,
          alignItems: "center",
          justifyContent: "center",
          gap: 0,
          paddingVertical: spacing.xs,
          backgroundColor: selected ? semantic.colors.brand : pressed ? semantic.colors.brandSoft : semantic.colors.surface,
          borderWidth: 2,
          borderColor: selected ? semantic.colors.brand : semantic.colors.borderLight,
        })}
      >
        <ScoreText style={{ fontSize: fontSize.xl4, fontWeight: fontWeights.medium, color: selected ? semantic.colors.textInverse : semantic.colors.text, ...tabular }}>
          {label}
        </ScoreText>
        {cue ? (
          <Text
            font="display"
            numberOfLines={1}
            adjustsFontSizeToFit
            minimumFontScale={0.7}
            style={{ fontSize: fontSize.xs, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.xs), color: cueColor, textAlign: "center", width: "100%", paddingHorizontal: spacing.xs }}
          >
            {cue.label.replace("!", "")}
          </Text>
        ) : null}
      </Pressable>
    </Animated.View>
  );
}

function ClearTile({ disabled, onPress }: { disabled?: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Clear score"
      disabled={disabled}
      onPress={onPress}
      pressScale={0.95}
      haptic={false}
      style={({ pressed }) => ({
        flex: 1,
        minHeight: SCORE_TILE_HEIGHT,
        borderRadius: radius.xl,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: pressed ? semantic.colors.surfaceMuted : semantic.colors.surface,
        borderWidth: 2,
        borderColor: semantic.colors.borderLight,
        opacity: disabled ? 0.4 : 1,
      })}
    >
      <Text variant="meta" font="display" style={{ textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.md), color: semantic.colors.textMuted }}>
        Clear
      </Text>
    </Pressable>
  );
}

function StepperButton({ label, dir, disabled, onPress }: { label: string; dir: 1 | -1; disabled?: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      onPress={onPress}
      pressScale={0.92}
      hitSlop={spacing.md}
      style={({ pressed }) => ({
        width: controls.stepperCtrl.sm,
        height: controls.stepperCtrl.sm,
        borderRadius: radius.lg,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: pressed ? semantic.colors.brandSoft : semantic.colors.surface,
        borderWidth: 2,
        borderColor: semantic.colors.borderLight,
      })}
    >
      <Text font="display" style={{ fontSize: fontSize.xl4, fontWeight: fontWeights.bold, color: semantic.colors.brand }}>
        {dir === 1 ? "+" : "–"}
      </Text>
    </Pressable>
  );
}

function PlayerNavButton({ dir, label, disabled, onPress }: { dir: 1 | -1; label: string; disabled?: boolean; onPress: () => void }) {
  const isNext = dir === 1;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      onPress={() => {
        if (disabled) return;
        haptic.tapTick();
        onPress();
      }}
      pressScale={0.97}
      haptic={false}
      hitSlop={spacing.sm}
      style={{
        flex: 1,
        minHeight: controls.listTile,
        flexDirection: "row",
        alignItems: "center",
        justifyContent: "center",
        gap: spacing.xs,
        borderRadius: radius.xl,
        backgroundColor: isNext ? semantic.colors.brand : semantic.colors.surface,
        borderWidth: 2,
        borderColor: isNext ? semantic.colors.brand : semantic.colors.borderLight,
        opacity: disabled ? 0.4 : 1,
      }}
    >
      {!isNext ? <ChevronLeft size={20} strokeWidth={2.6} color={semantic.colors.text} /> : null}
      <Text
        font="display"
        style={{
          fontSize: fontSize.md,
          fontWeight: fontWeights.medium,
          textTransform: "uppercase",
          letterSpacing: wideTrackingFor(fontSize.sm),
          color: isNext ? semantic.colors.textInverse : semantic.colors.text,
        }}
      >
        {isNext ? "Next" : "Prev"}
      </Text>
      {isNext ? <ChevronRight size={20} strokeWidth={2.6} color={semantic.colors.textInverse} /> : null}
    </Pressable>
  );
}

function ScoredCounter({ scored, total, complete }: { scored: number; total: number; complete: boolean }) {
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.xs,
        backgroundColor: complete ? semantic.colors.accent : semantic.colors.inverseGlass,
        paddingHorizontal: spacing.mdg,
        paddingVertical: spacing.xs,
        borderRadius: radius.full,
      }}
    >
      {complete ? <Check size={12} strokeWidth={3} color={semantic.colors.textOnGold} /> : null}
      <Text font="display" style={{ fontSize: fontSize.sm, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm), color: complete ? semantic.colors.textOnGold : semantic.colors.textInverse }}>
        Scored {scored}/{total}
      </Text>
    </View>
  );
}

function HolePill({ hole, current, locked, onPress }: { hole: number; current: boolean; locked: boolean; onPress: () => void }) {
  const bg = current ? semantic.colors.accent : locked ? semantic.colors.inverseGlass : semantic.colors.inverseGlassStrong;
  const fg = current ? semantic.colors.textOnGold : locked ? semantic.colors.textInverseMuted : semantic.colors.textInverse;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: current, disabled: locked }}
      accessibilityLabel={`Hole ${hole}${locked ? ", locked" : ""}`}
      disabled={locked}
      onPress={locked ? undefined : onPress}
      pressScale={0.9}
      style={{
        minWidth: controls.holePill - 6,
        height: controls.holePill - 8,
        paddingHorizontal: spacing.smd,
        borderRadius: radius.full,
        alignItems: "center",
        justifyContent: "center",
        gap: spacing.xs / 2,
        backgroundColor: bg,
        borderWidth: current ? 2 : 0,
        borderColor: current ? semantic.colors.accentSoft : undefined,
        opacity: locked ? 0.55 : 1,
      }}
    >
      <ScoreText style={{ fontSize: fontSize.xl, fontWeight: fontWeights.medium, color: fg }}>{hole}</ScoreText>
      {locked ? <Lock size={10} strokeWidth={2.6} color={fg} /> : null}
    </Pressable>
  );
}

function ParReadout({ value, vsPar }: { value: number; vsPar: ReturnType<typeof scoreVsPar> | null }) {
  if (value <= 0) {
    return (
      <View style={{ minWidth: controls.listTile, alignItems: "center", gap: spacing.xs, backgroundColor: semantic.colors.surface, borderRadius: radius.lg, borderWidth: 1, borderColor: semantic.colors.borderLight, paddingHorizontal: spacing.mdg, paddingVertical: spacing.smd }}>
        <ScoreText style={{ fontSize: fontSize.xl5, fontWeight: fontWeights.medium, color: semantic.colors.textMuted, ...tabular }}>–</ScoreText>
        <Text variant="caption" tone="textMuted" font="display" style={{ textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.xs) }}>No score</Text>
      </View>
    );
  }
  return (
    <View style={{ minWidth: controls.listTile, alignItems: "center", gap: spacing.xs, backgroundColor: semantic.colors.surface, borderRadius: radius.lg, borderWidth: 1, borderColor: semantic.colors.borderLight, paddingHorizontal: spacing.mdg, paddingVertical: spacing.smd }}>
      <ScoreText style={{ fontSize: fontSize.xl5, fontWeight: fontWeights.medium, color: semantic.colors.text, ...tabular }}>{value}</ScoreText>
      {vsPar ? (
        <Text font="display" style={{ fontSize: fontSize.xs, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.xs), color: vsPar.color }}>
          {vsPar.label.replace("!", "")}
        </Text>
      ) : null}
    </View>
  );
}

export { toParLabel };
