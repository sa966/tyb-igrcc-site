/**
 * TYB radius tokens — atomic.
 */

export const radius = {
  /** 6 px */
  xs: 6,
  /** 8 px */
  sm: 8,
  /** 10 px */
  md: 10,
  /** 12 px — inputs, small buttons, time tiles */
  lg: 12,
  /** 14 px */
  lgx: 14,
  /** 16 px — cards, buttons */
  xl: 16,
  /** 20 px */
  xxl: 20,
  /** 24 px — hero cards, sheets */
  xl3: 24,
  /** 28 px — sheet top corners (tailwind 4xl) */
  xl4: 28,
  /** Fully round */
  full: 9999,
} as const;

export type Radius = typeof radius;
export type RadiusToken = keyof Radius;
