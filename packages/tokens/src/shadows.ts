/**
 * TYB elevation (shadow) tokens — atomic.
 *
 * React Native shadows are platform-specific; these expose the descriptor
 * values that `@tyb/ui-native` resolves into a platform shadow object.
 */

export const shadows = {
  /** Raised card on canvas. */
  card: {
    color: "rgba(18, 53, 36, 0.08)",
    offset: { width: 0, height: 2 },
    radius: 12,
    elevation: 3,
  } as const,
  /** The softer, wider lift of the new look (feature flag `ui_revamp`). */
  cardSoft: {
    color: "rgba(18, 53, 36, 0.12)",
    offset: { width: 0, height: 8 },
    radius: 20,
    elevation: 4,
  } as const,
  /** Bottom sheet. */
  sheet: {
    color: "rgba(18, 53, 36, 0.28)",
    offset: { width: 0, height: -8 },
    radius: 32,
    elevation: 24,
  } as const,
  /** Device frame / full-screen surfaces. */
  frame: {
    color: "rgba(18, 53, 36, 0.45)",
    offset: { width: 0, height: 24 },
    radius: 48,
    elevation: 40,
  } as const,
  /** Floating button. */
  float: {
    color: "rgba(18, 53, 36, 0.18)",
    offset: { width: 0, height: 6 },
    radius: 16,
    elevation: 6,
  } as const,
  /** Soft green glow under a filled score dial/tile (the "committed" state). */
  glow: {
    color: "rgba(18, 53, 36, 0.35)",
    offset: { width: 0, height: 6 },
    radius: 14,
    elevation: 6,
  } as const,
  /** Warm glow under the gold save pill. */
  glowGold: {
    color: "rgba(201, 150, 43, 0.4)",
    offset: { width: 0, height: 8 },
    radius: 18,
    elevation: 8,
  } as const,
} as const;

export type Shadows = typeof shadows;
export type ShadowToken = keyof Shadows;

export const zIndex = {
  base: 0,
  raised: 10,
  sticky: 20,
  overlay: 30,
  modal: 40,
  toast: 50,
} as const;
