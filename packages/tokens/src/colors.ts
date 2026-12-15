/**
 * TYB color palette — atomic.
 *
 * Every color used anywhere in the TYB apps must come from this file (or a
 * semantic alias in `semantic.ts`). No hex literals in components/screens.
 */

export const palette = {
  /** Deep greens — primary brand. 900 is the signature fairway dark. */
  fairway: {
    50: "#F0F5F2",
    100: "#DCE8E0",
    200: "#BDD2C5",
    300: "#7FA98D",
    400: "#5C9370",
    500: "#3E7D5A",
    600: "#2E6647",
    700: "#1F5137",
    800: "#17402C",
    900: "#123524",
  } as const,

  /** Warm off-whites used as app canvas / raised surfaces. */
  cream: "#F6F2E9" as const,
  canvas: "#EFE9DC" as const,

  /** Warm tan used for time tiles, dividers and muted surfaces. */
  sand: {
    DEFAULT: "#E7DFCE",
    dark: "#D5C9AF",
  } as const,

  /** Accent gold — starter role, CTAs, badges, membership ring. */
  gold: {
    100: "#F5E7C6",
    /** Bright website gold: highlights on dark green. */
    400: "#E3BC6A",
    500: "#C9962B",
    700: "#9A6F16",
  } as const,

  /** Terracotta clay — destructive / over-par emphasis. */
  clay: {
    DEFAULT: "#B4471F",
    100: "#F6DFD6",
  } as const,

  /** Near-black ink — primary text. */
  ink: "#1A1D1A" as const,

  /** Neutral grey-green for secondary text. */
  stone: {
    DEFAULT: "#6E7A70",
    300: "#A9B2AB",
  } as const,

  /** Handicap grade colours (A = best → E). */
  grade: {
    a: "#C9962B",
    b: "#1F5137",
    c: "#6E9B7B",
    d: "#B08A57",
    e: "#7C8580",
  } as const,

  /** Account-role colours used across workspaces. */
  role: {
    player: "#1F5137",
    starter: "#C9962B",
    marshal: "#14625E",
    admin: "#1A1D1A",
  } as const,

  /** Neutrals. */
  white: "#FFFFFF",
  black: "#000000",
  transparent: "transparent",

  /** Gold-on-gold text (dark warm ink). */
  goldInk: "#231703",
} as const;

export type Palette = typeof palette;
export type ColorName = keyof Palette;

/**
 * Multi-stop gradients. The only place gradient stops are defined; components
 * read them through `semantic.gradient`, never as inline hex arrays.
 *
 * `brand` is the fairway sweep used to fill a committed score (dial/tile) —
 * a touch brighter than the flat brand green so a filled score reads as
 * "locked in" against a cream ground.
 */
export const gradient = {
  brand: ["#2E8B57", "#1B5E3A", "#0D3B20"],
} as const;

export type Gradient = typeof gradient;
