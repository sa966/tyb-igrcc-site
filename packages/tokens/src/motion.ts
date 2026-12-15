/**
 * TYB motion tokens — springs, not durations.
 *
 * Springs are described the way Apple does (WWDC "Designing Fluid
 * Interfaces"): a damping ratio (1 = no overshoot, < 1 = bounce) and a
 * response (roughly how fast it gets there, in seconds — not a duration).
 * `spring()` converts that pair into the stiffness/damping/mass React
 * Native's `Animated.spring` takes. Springs start from the current on-screen
 * value, so anything animated with them can be interrupted and reversed.
 */

export interface SpringConfig {
  stiffness: number;
  damping: number;
  mass: number;
}

export function spring(response: number, dampingRatio = 1, mass = 1): SpringConfig {
  const angularFrequency = (2 * Math.PI) / response;
  return {
    stiffness: angularFrequency * angularFrequency * mass,
    damping: 4 * Math.PI * dampingRatio * mass / response,
    mass,
  };
}

export const springs = {
  /** Default for UI that just changes state — critically damped, no bounce. */
  default: spring(0.35, 1),
  /** Press release / small state flips. */
  snappy: spring(0.25, 1),
  /** Sheets and drawers opened by a tap. */
  sheet: spring(0.35, 1),
  /** Only after a gesture that carried momentum (a flick, a throw). */
  momentum: spring(0.35, 0.8),
} as const;

export const pressFeedback = {
  /** Smallest scale a pressed control reaches (small buttons). */
  minScale: 0.97,
  /** Large surfaces shrink by at most this many points in width, so a big
   *  card dips as subtly as a button instead of lurching. */
  maxShrink: 8,
  /** Press-down is a quick ease-out, so feedback lands on touch-down. */
  pressInMs: 90,
  /** Opacity used instead of scaling when Reduce Motion is on. */
  reducedMotionOpacity: 0.6,
} as const;

/** Apple's scroll-deceleration projection: where a flick released at
 *  `velocity` (points/second) would come to rest. Use it to pick a snap
 *  target from where the gesture is *going*, not where it was released. */
export function projectMomentum(velocity: number, decelerationRate = 0.998): number {
  return ((velocity / 1000) * decelerationRate) / (1 - decelerationRate);
}

/** Progressive resistance past a boundary instead of a hard stop. */
export function rubberband(overshoot: number, dimension: number, constant = 0.55): number {
  return (overshoot * dimension * constant) / (dimension + constant * Math.abs(overshoot));
}
