import { useEffect, useState } from "react";
import { Animated, Easing, View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { Minus, Plus } from "lucide-react-native";
import { controls, radius, semantic, spacing, spring } from "@tyb/tokens";
import { ScoreText, Text } from "../primitives/Text";
import { PressableScale } from "../primitives/PressableScale";
import { useReduceMotion } from "../motion/useReduceMotion";

/** Entering a score is a commit, so its dial settles with a slight overshoot. */
const SCORE_POP_SPRING = spring(0.3, 0.8);

export interface ScoreStepperProps {
  value: number;
  onChange: (next: number) => void;
  min?: number;
  max?: number;
  size?: "sm" | "md" | "lg";
  disabled?: boolean;
  /** When given, shows a color-coded "Birdie!/Par/Bogey" readout below the
   *  stepper for what was just entered against this hole's par. */
  par?: number;
  /** Replaces the −/+ buttons with a grid of score tiles (1 to `max`) below
   *  the dial: one tap sets the score, so a 14 is as quick as a 4. The last
   *  tile reads "max+" and opens a −/+ stepper for higher scores. Clear
   *  removes it. */
  keypad?: boolean;
}

export interface ScoreVsPar {
  label: string;
  color: string;
  emoji: string;
}

/** How a stroke count reads against par — the vocabulary every golfer
 *  already knows, so entering a score gives instant, satisfying feedback
 *  instead of just a bare number. */
export function scoreVsPar(strokes: number, par: number): ScoreVsPar {
  const diff = strokes - par;
  if (diff <= -3) return { label: "Albatross!", color: semantic.colors.accentStrong, emoji: "🦢" };
  if (diff === -2) return { label: "Eagle!", color: semantic.colors.accentStrong, emoji: "🦅" };
  if (diff === -1) return { label: "Birdie!", color: semantic.colors.brand, emoji: "🐦" };
  if (diff === 0) return { label: "Par", color: semantic.colors.brandStrong, emoji: "✓" };
  if (diff === 1) return { label: "Bogey", color: semantic.colors.textMuted, emoji: "" };
  if (diff === 2) return { label: "Double bogey", color: semantic.colors.danger, emoji: "" };
  return { label: `+${diff}`, color: semantic.colors.danger, emoji: "" };
}

const BRAND_GRADIENT = semantic.gradient.brand as readonly [string, string, string];

const TILES_PER_ROW = 5;
/** Highest score the keypad's "20+" stepper goes to. */
const KEYPAD_STEPPER_MAX = 99;

/** −/+ stepper used for stroke entry (0–20 range by default). The score
 *  itself renders as a big gradient-filled dial once set (matching the
 *  hero-card treatment used elsewhere), with a small pop animation on every
 *  change and, when `par` is given, a color-coded Birdie/Par/Bogey readout —
 *  so entering a score feels like a golf app, not a number input. Pass
 *  `keypad` to swap the −/+ buttons for a grid of 1–20 score tiles. */
export function ScoreStepper({ value, onChange, min = 0, max = 20, size = "lg", disabled, par, keypad }: ScoreStepperProps) {
  const dim = controls.stepperCtrl[size];
  const iconSize = controls.stepperIcon[size];
  const dialSize = controls.stepperDial[size];
  const dialFont = controls.stepperDialFont[size];

  const [scale] = useState(() => new Animated.Value(1));
  // Keypad: the last tile ("20+") opens a −/+ stepper for scores past it.
  const [stepperOpen, setStepperOpen] = useState(false);
  // Shown from max−1 up, so it can step back down to 19; lower scores use
  // the tiles, and moving to a hole/player with a normal score hides it.
  const showStepper = Boolean(keypad) && (value > max || (stepperOpen && value >= max - 1));
  const reduceMotion = useReduceMotion();
  const hasValue = value > 0;
  useEffect(() => {
    if (reduceMotion) return;
    // Dip from wherever the dial currently is (rapid taps never jump back
    // to a fixed start), then settle.
    scale.stopAnimation();
    Animated.sequence([
      Animated.timing(scale, { toValue: 0.9, duration: 70, easing: Easing.out(Easing.quad), useNativeDriver: true }),
      Animated.spring(scale, { toValue: 1, ...SCORE_POP_SPRING, useNativeDriver: true }),
    ]).start();
  }, [value, scale, reduceMotion]);

  const feedback = hasValue && par != null ? scoreVsPar(value, par) : null;

  const ctrl = (fn: () => void, Icon: typeof Minus, label: string) => (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      pressScale={0.92}
      disabled={disabled}
      onPress={() => {
        fn();
      }}
      hitSlop={8}
      style={({ pressed }) => ({
        width: dim,
        height: dim,
        borderRadius: radius.lg,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: pressed ? semantic.colors.brandSoft : semantic.colors.surface,
        borderWidth: 2,
        borderColor: pressed ? semantic.colors.brand : semantic.colors.borderLight,
      })}
    >
      <Icon size={iconSize} strokeWidth={3} color={semantic.colors.brand} />
    </PressableScale>
  );

  const tiles = Array.from({ length: Math.max(0, max - Math.max(min, 1) + 1) }, (_, i) => Math.max(min, 1) + i);
  const tileRows: number[][] = [];
  for (let i = 0; i < tiles.length; i += TILES_PER_ROW) tileRows.push(tiles.slice(i, i + TILES_PER_ROW));

  return (
    <View style={{ alignItems: "center" }}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.xl }}>
        {!keypad && ctrl(() => value > min && onChange(value - 1), Minus, "Decrease score")}

        <Animated.View style={{ transform: [{ scale }] }}>
          {hasValue ? (
            <LinearGradient
              colors={BRAND_GRADIENT}
              start={{ x: 0.2, y: 0 }}
              end={{ x: 0.8, y: 1 }}
              style={{
                width: dialSize,
                height: dialSize,
                borderRadius: radius.xl4,
                alignItems: "center",
                justifyContent: "center",
                shadowColor: semantic.shadows.glow.color,
                shadowOffset: semantic.shadows.glow.offset,
                shadowOpacity: 1,
                shadowRadius: semantic.shadows.glow.radius,
                elevation: semantic.shadows.glow.elevation,
              }}
            >
              <ScoreText variant="heading" style={{ color: semantic.colors.textInverse, fontSize: dialFont }}>
                {value}
              </ScoreText>
            </LinearGradient>
          ) : (
            <View
              style={{
                width: dialSize,
                height: dialSize,
                borderRadius: radius.xl4,
                alignItems: "center",
                justifyContent: "center",
                backgroundColor: semantic.colors.surfaceMuted,
                borderWidth: 2,
                borderColor: semantic.colors.borderLight,
                borderStyle: "dashed",
              }}
            >
              <ScoreText variant="heading" style={{ color: semantic.colors.textMuted, fontSize: dialFont }}>
                –
              </ScoreText>
            </View>
          )}
        </Animated.View>

        {!keypad && ctrl(() => value < max && onChange(value + 1), Plus, "Increase score")}
      </View>

      {/* Fixed-height slot for the Birdie/Par/Bogey readout — always
          reserved (even when empty) so the keypad below never shifts as
          feedback appears or changes under the user's fingers. */}
      <View style={{ height: controls.stepperFeedback, alignItems: "center", justifyContent: "center", marginTop: spacing.mdg }}>
        {feedback ? (
          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              gap: spacing.xs,
              borderRadius: radius.full,
              paddingHorizontal: spacing.lgx,
              paddingVertical: spacing.smd,
              backgroundColor: `${feedback.color}1A`,
            }}
          >
            {feedback.emoji ? <Text style={{ fontSize: 15 }}>{feedback.emoji}</Text> : null}
            <Text variant="body" style={{ fontWeight: "800", color: feedback.color }}>{feedback.label}</Text>
          </View>
        ) : null}
      </View>

      {keypad ? (
        <View style={{ marginTop: spacing.md, width: "100%", maxWidth: controls.stepperKeypadMaxWidth, gap: spacing.smd }}>
          {tileRows.map((row, ri) => (
            <View key={ri} style={{ flexDirection: "row", gap: spacing.smd }}>
              {row.map((n) => {
                const isPlus = n === max;
                const on = isPlus ? value >= max : n === value;
                return (
                  <PressableScale
                    key={n}
                    pressScale={0.95}
                    accessibilityRole="button"
                    accessibilityLabel={isPlus ? `${max} or more strokes` : `${n} strokes`}
                    accessibilityState={{ selected: on }}
                    disabled={disabled}
                    onPress={() => {
                      if (isPlus) {
                        setStepperOpen(true);
                        if (value < max) onChange(max);
                      } else {
                        setStepperOpen(false);
                        onChange(n);
                      }
                    }}
                    style={({ pressed }) => ({
                      flex: 1,
                      height: controls.stepperTile,
                      borderRadius: radius.lg,
                      alignItems: "center",
                      justifyContent: "center",
                      backgroundColor: on ? semantic.colors.brand : pressed ? semantic.colors.brandSoft : semantic.colors.surface,
                      borderWidth: 2,
                      borderColor: on || pressed ? semantic.colors.brand : semantic.colors.borderLight,
                    })}
                  >
                    <Text variant="body" style={{ fontWeight: "800", fontSize: 22, color: on ? semantic.colors.textInverse : semantic.colors.brand }}>
                      {isPlus ? `${n}+` : n}
                    </Text>
                  </PressableScale>
                );
              })}
              {/* Keep the last row's tiles the same width as the rest. */}
              {Array.from({ length: TILES_PER_ROW - row.length }, (_, i) => <View key={`pad-${i}`} style={{ flex: 1 }} />)}
            </View>
          ))}
          {showStepper ? (
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.xl, marginTop: spacing.xs }}>
              {ctrl(() => value > 1 && onChange(value - 1), Minus, "Decrease score")}
              <Text variant="body" style={{ fontWeight: "800", fontSize: 22, minWidth: 40, textAlign: "center", color: semantic.colors.text }}>
                {value || max}
              </Text>
              {ctrl(() => onChange(Math.min(KEYPAD_STEPPER_MAX, Math.max(value, max - 1) + 1)), Plus, "Increase score")}
            </View>
          ) : null}
          <PressableScale
            pressScale={0.97}
            accessibilityRole="button"
            accessibilityLabel="Clear score"
            disabled={disabled || !hasValue}
            onPress={() => {
              setStepperOpen(false);
              onChange(0);
            }}
            style={({ pressed }) => ({
              height: controls.stepperClear,
              borderRadius: radius.lg,
              alignItems: "center",
              justifyContent: "center",
              backgroundColor: pressed ? semantic.colors.surfaceMuted : "transparent",
              opacity: hasValue ? 1 : 0.4,
            })}
          >
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.textMuted }}>Clear score</Text>
          </PressableScale>
        </View>
      ) : null}
    </View>
  );
}

export function toParLabel(toPar: number): string {
  if (toPar === 0) return "E";
  return toPar > 0 ? `+${toPar}` : `${toPar}`;
}
