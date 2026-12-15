/**
 * TYB spacing scale — atomic.
 *
 * Mirrors the Tailwind scale used by the original prototype (0.25rem steps),
 * expressed in logical pixels. Use `spacing.n` — never raw numbers — for any
 * margin/padding/gap in components and screens.
 */

export const spacing = {
  /** 0 */
  none: 0,
  /** 1 px */
  hairline: 1,
  /** 2 px */
  xs: 2,
  /** 4 px */
  sm: 4,
  /** 6 px */
  smd: 6,
  /** 8 px */
  md: 8,
  /** 10 px */
  mdg: 10,
  /** 12 px */
  lg: 12,
  /** 14 px */
  lgx: 14,
  /** 16 px */
  xl: 16,
  /** 20 px */
  xxl: 20,
  /** 24 px */
  xl3: 24,
  /** 28 px */
  xl4: 28,
  /** 32 px */
  xl5: 32,
  /** 36 px */
  xl6: 36,
  /** 40 px */
  xl7: 40,
  /** 44 px */
  xl8: 44,
  /** 48 px */
  xl9: 48,
  /** 56 px */
  xl10: 56,
  /** 64 px */
  xl11: 64,
} as const;

export type Spacing = typeof spacing;
export type SpacingToken = keyof Spacing;
