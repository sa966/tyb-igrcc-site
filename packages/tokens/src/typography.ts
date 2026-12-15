/**
 * TYB typography tokens — atomic.
 *
 * Font families, sizes and line heights used by `@tyb/ui-native` Text/Heading
 * primitives. Every screen reads from these tokens; no literal font sizes.
 */

export const fonts = {
  /** Primary UI font: General Sans, the same face as the website. */
  sans: "GeneralSans",
  /** Numerals font (scores, countdowns, big figures). */
  display: "GeneralSans",
  /** Headline serif for screen titles and hero text (Fraunces). */
  serif: "Fraunces",
  /** Monospace numerics for scores. */
  mono: "GeneralSans",
} as const;

/** The faces used before the new look: the app falls back to these when the
 *  `ui_revamp` flag is off. */
export const legacyFonts = {
  sans: "Inter",
  display: "InterTight",
} as const;

export const fontWeights = {
  regular: "400",
  medium: "500",
  semibold: "600",
  bold: "700",
  extrabold: "800",
} as const;

export type FontWeight = (typeof fontWeights)[keyof typeof fontWeights];

export const fontSize = {
  /** 10 — captions, tags */
  xs: 10,
  /** 10.5 — tiny labels */
  xssm: 10.5,
  /** 11 — eyebrow labels */
  sm: 11,
  /** 11.5 — secondary labels */
  smd: 11.5,
  /** 12 — meta text */
  md: 12,
  /** 12.5 — meta emphasis */
  mdg: 12.5,
  /** 13 — body small */
  lg: 13,
  /** 13.5 — body */
  lgx: 13.5,
  /** 14 — body large / inputs */
  xl: 14,
  /** 15 — section titles */
  xxl: 15,
  /** 17 — card numerals */
  xl3: 17,
  /** 18 — hero mark */
  xl4: 18,
  /** 24 — screen display */
  xl5: 24,
  /** 30 — auth display */
  xl6: 30,
  /** 44 — countdown numerals */
  xl7: 44,
  /** 72 — hole-station hero numeral */
  xl8: 72,
} as const;

export const lineHeight = {
  tight: 1.05,
  snug: 1.15,
  normal: 1.4,
  relaxed: 1.6,
  /** Fitting height for the display/numeral faces (InterTight metrics). */
  display: 1.25,
} as const;

/** Semantic type roles → token lookup. Screens use these roles, not sizes. */
export const typeRoles = {
  /** Captions / helper text */
  caption: { fontSize: fontSize.xs, lineHeight: lineHeight.normal, weight: fontWeights.medium },
  /** Eyebrow / section tags */
  eyebrow: { fontSize: fontSize.sm, lineHeight: lineHeight.normal, weight: fontWeights.bold },
  /** Secondary meta text */
  meta: { fontSize: fontSize.md, lineHeight: lineHeight.normal, weight: fontWeights.medium },
  /** Body copy */
  body: { fontSize: fontSize.lg, lineHeight: lineHeight.normal, weight: fontWeights.medium },
  /** Emphasised body */
  bodyStrong: { fontSize: fontSize.lg, lineHeight: lineHeight.normal, weight: fontWeights.bold },
  /** Input text */
  input: { fontSize: fontSize.xl, lineHeight: lineHeight.normal, weight: fontWeights.semibold },
  /** Small headings / button labels */
  label: { fontSize: fontSize.xxl, lineHeight: lineHeight.snug, weight: fontWeights.bold },
  /** Card headings */
  heading: { fontSize: fontSize.xl4, lineHeight: lineHeight.snug, weight: fontWeights.extrabold },
  /** Screen headings */
  display: { fontSize: fontSize.xl5, lineHeight: lineHeight.display, weight: fontWeights.extrabold },
  /** Auth / hero display */
  displayLg: { fontSize: fontSize.xl6, lineHeight: lineHeight.display, weight: fontWeights.extrabold },
  /** Countdown numerals */
  numeral: { fontSize: fontSize.xl7, lineHeight: lineHeight.display, weight: fontWeights.extrabold },
  /** Hole-station hero numeral — big, regular weight, tight. */
  station: { fontSize: fontSize.xl8, lineHeight: lineHeight.tight, weight: fontWeights.regular },
} as const;

export type TypeRole = keyof typeof typeRoles;

/**
 * Letter-spacing in points for a font size. Tracking is size-specific
 * (Apple, "The Details of UI Typography"): large display text reads too
 * loose at 0 and wants negative tracking, small text wants a touch more
 * room. Never one value for every size.
 */
export function trackingFor(fontSize: number): number {
  let em: number;
  if (fontSize >= 28) em = -0.022;
  else if (fontSize >= 20) em = -0.017;
  else if (fontSize >= 17) em = -0.012;
  else if (fontSize >= 14) em = -0.006;
  else if (fontSize >= 12) em = 0;
  else em = 0.01;
  return Math.round(fontSize * em * 100) / 100;
}

/**
 * Letter-spacing (points) for the small UPPERCASE mono micro-labels the
 * marketing site uses for eyebrows and tags — a wide ~0.14em so a short,
 * all-caps label reads as a deliberate label, not shouted body text.
 */
export function wideTrackingFor(fontSize: number): number {
  return Math.round(fontSize * 0.14 * 100) / 100;
}
