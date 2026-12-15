/**
 * TYB control-dimension tokens — atomic.
 *
 * Fixed pixel sizes for interactive controls that a flex/percentage layout
 * can't express (a square score tile, a round back button, the score dial).
 * Screens and components read these instead of hardcoding widths/heights.
 * `minTouch` is the one accessibility floor every control is measured against.
 */

export const controls = {
  /** Minimum accessible touch target (points), both dimensions. */
  minTouch: 44,

  /** Translucent circular back button in a screen hero. */
  backButton: 40,

  /** Leading icon/numeral tile on a list row. */
  listTile: 44,

  /** Player-progress initials chip in the hole station. */
  progressChip: 40,

  /** Hole-strip pill (one per hole); min-touch square. */
  holePill: 44,

  /** Score-key grid tile — big and square-ish for one-handed sunlight taps. */
  scoreTile: 62,

  /** Legacy compact hole-row geometry (golfer-style column list). */
  holeRow: 50,
  holeCol: 34,

  /** ScoreStepper −/+ control size, by `size` prop. */
  stepperCtrl: { sm: 40, md: 52, lg: 60 },
  /** ScoreStepper committed-score dial size, by `size` prop. */
  stepperDial: { sm: 56, md: 76, lg: 84 },
  /** ScoreStepper dial numeral size, by `size` prop. */
  stepperDialFont: { sm: 22, md: 30, lg: 34 },
  /** ScoreStepper −/+ icon size, by `size` prop. */
  stepperIcon: { sm: 17, md: 22, lg: 24 },
  /** ScoreStepper keypad tile height. */
  stepperTile: 50,
  /** ScoreStepper clear-button height and feedback-slot height. */
  stepperClear: 44,
  stepperFeedback: 52,
  /** ScoreStepper keypad max content width. */
  stepperKeypadMaxWidth: 360,
} as const;

export type Controls = typeof controls;
export type ControlToken = keyof Controls;
