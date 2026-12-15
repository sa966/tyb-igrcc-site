import { gradient, palette } from "./colors";
import { radius } from "./radius";
import { spacing } from "./spacing";
import { shadows } from "./shadows";
import { controls } from "./controls";
import { fonts, fontWeights, typeRoles } from "./typography";

/**
 * Semantic tokens — the ONLY interface components/screens should import.
 *
 * Components never reference `palette` directly; they consume these semantic
 * roles so a theme change (e.g. dark mode) stays a one-file change.
 */
export const semantic = {
  colors: {
    // Canvas & surfaces
    background: palette.canvas,
    surface: palette.white,
    surfaceElevated: palette.white,
    surfaceMuted: palette.sand.DEFAULT,
    overlay: "rgba(18, 53, 36, 0.55)",

    // Brand
    brand: palette.fairway[900],
    brandStrong: palette.fairway[800],
    brandSoft: palette.fairway[100],
    brandMuted: palette.fairway[300],
    accent: palette.gold[500],
    accentStrong: palette.gold[700],
    accentSoft: palette.gold[100],
    /** Bright gold for text and buttons on deep green. */
    accentBright: palette.gold[400],
    accentInk: palette.goldInk,

    // Text
    text: palette.ink,
    textMuted: palette.stone.DEFAULT,
    textInverse: palette.white,
    textInverseMuted: palette.fairway[300],
    textInverseSoft: "rgba(255, 255, 255, 0.85)",
    textOnGold: palette.goldInk,

    // Translucent "glass" over brand/photographic surfaces. Named by purpose
    // so the raw rgba(255,255,255,…) overlays never appear in a screen again.
    inverseGlass: "rgba(255, 255, 255, 0.10)",
    inverseGlassStrong: "rgba(255, 255, 255, 0.18)",
    /** Near-opaque surface for a footer bar floating over content. */
    surfaceScrim: "rgba(255, 255, 255, 0.95)",

    // Feedback
    danger: palette.clay.DEFAULT,
    dangerSoft: palette.clay[100],
    success: palette.fairway[500],
    warning: palette.gold[500],

    // Hairline borders
    border: palette.sand.dark,
    borderLight: palette.sand.DEFAULT,

    // Handicap grades
    grade: palette.grade,

    // Roles
    role: palette.role,
  },

  /** Multi-stop gradients (fills for committed scores). */
  gradient: {
    brand: gradient.brand,
  },

  spacing,
  radius,
  shadows,
  controls,
  fonts,
  fontWeights,
  type: typeRoles,
} as const;

export type Semantic = typeof semantic;
