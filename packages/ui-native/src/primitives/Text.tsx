import {
  Platform,
  StyleSheet,
  Text as RNText,
  type TextProps as RNTextProps,
  type StyleProp,
  type TextStyle,
} from "react-native";
import { fonts, legacyFonts, semantic, trackingFor, typeRoles, type TypeRole } from "@tyb/tokens";
import { isUiRevamp } from "../ui-mode";

export type TextVariant = TypeRole;
export type FontFamily = keyof typeof fonts;

/** Scalar color roles (excludes nested grade/role groups). */
export type TextTone = Exclude<keyof typeof semantic.colors, "grade" | "role">;

/**
 * Font family for a face + weight.
 *
 * Convention: weights register in the app as `<Base>` (400) and `<Base>-<weight>`
 * (e.g. "Inter-600", "InterTight-800"). On web the browser resolves the base
 * family and synthesizes the weight.
 */
export function familyFor(font: FontFamily, weight: number): string {
  if (!isUiRevamp()) {
    // The look from before the revamp: Inter for everything (no serif).
    const legacy = font === "display" ? legacyFonts.display : legacyFonts.sans;
    if (Platform.OS === "web") return legacy;
    return weight === 400 ? legacy : `${legacy}-${weight}`;
  }
  if (font === "serif") {
    // Fraunces registers 600 as the base face and 700 as "-700".
    if (Platform.OS === "web") return fonts.serif;
    return weight >= 700 ? `${fonts.serif}-700` : fonts.serif;
  }
  const base = font === "display" ? fonts.display : fonts.sans;
  if (Platform.OS === "web") return base;
  return weight === 400 ? base : `${base}-${weight}`;
}

/** Screen headings are set in the serif unless a screen asks for another face. */
const SERIF_VARIANTS: ReadonlySet<string> = new Set(["display", "displayLg"]);

/** Text inside a TextInput (value and placeholder): the app's Inter with the
 *  same tracking as `Text`, not the wider system font. */
export function inputTextStyle(fontSize = 14, weight = 600): TextStyle {
  return {
    fontSize,
    fontFamily: familyFor("sans", weight),
    // Native picks the weight from the family name; web needs fontWeight.
    ...(Platform.OS === "web" ? { fontWeight: String(weight) as TextStyle["fontWeight"] } : {}),
    letterSpacing: trackingFor(fontSize),
  };
}

export interface TextProps extends RNTextProps {
  variant?: TextVariant;
  font?: FontFamily;
  color?: string;
  /** Convenience: apply `semantic.colors.<key>`. */
  tone?: TextTone;
  style?: StyleProp<TextStyle>;
}

/**
 * Primitive text. Every label/heading/caption in the app goes through this
 * component; it is the only place font sizes and weights are applied.
 */
export function Text({
  variant = "body",
  font,
  color,
  tone,
  style,
  ...rest
}: TextProps) {
  const role = typeRoles[variant];
  const flat = StyleSheet.flatten(style);
  const fontSize = typeof flat?.fontSize === "number" ? flat.fontSize : role.fontSize;
  const fontWeight = flat?.fontWeight ?? role.weight;
  return (
    <RNText
      {...rest}
      style={[
        {
          fontFamily: familyFor(font ?? (isUiRevamp() && SERIF_VARIANTS.has(variant) ? "serif" : "sans"), Number(fontWeight)),
          fontSize,
          lineHeight: fontSize * role.lineHeight,
          // Size-specific tracking (tighter as type grows); a screen's own
          // letterSpacing still wins since `style` comes after.
          letterSpacing: trackingFor(fontSize),
          fontWeight,
          color: color ?? (tone ? semantic.colors[tone] : semantic.colors.text),
        },
        style,
        // The weight is already in the family name ("Fraunces-700"). On Android
        // a numeric weight of 700 or more asks for the bold style of a family
        // that only has a regular face, and the phone swaps in the system bold
        // font; so native text never sends one.
        Platform.OS === "web" || !isUiRevamp() ? null : { fontWeight: "normal" as const },
      ]}
    />
  );
}

export const Caption = (p: Omit<TextProps, "variant">) => <Text variant="caption" {...p} />;
export const Eyebrow = (p: Omit<TextProps, "variant">) => <Text variant="eyebrow" {...p} />;
export const Meta = (p: Omit<TextProps, "variant">) => <Text variant="meta" {...p} />;
export const Body = (p: Omit<TextProps, "variant">) => <Text variant="body" {...p} />;
export const BodyStrong = (p: Omit<TextProps, "variant">) => <Text variant="bodyStrong" {...p} />;
export const Label = (p: Omit<TextProps, "variant">) => <Text variant="label" {...p} />;
export const Heading = (p: Omit<TextProps, "variant">) => <Text variant="heading" {...p} />;
export const Display = (p: Omit<TextProps, "variant">) => <Text variant="display" {...p} />;
export const DisplayLg = (p: Omit<TextProps, "variant">) => <Text variant="displayLg" {...p} />;
export const Numeral = (p: Omit<TextProps, "variant">) => <Text variant="numeral" {...p} />;

/** Numerals use the display face by default. */
export function ScoreText(props: TextProps) {
  return <Text font="display" {...props} />;
}
