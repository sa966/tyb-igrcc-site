import { Platform } from "react-native";
import { isReduceMotionNow } from "../motion/useReduceMotion";

/**
 * Thin, crash-proof wrapper over `expo-haptics`.
 *
 * Haptics are a nicety, never a dependency: the module is loaded lazily and
 * every call is guarded, so the kit works unchanged if the native module is
 * missing, on web (where there is no haptic engine), or while the OS "Reduce
 * Motion" setting is on — in all of those cases the helpers simply no-op.
 */

interface HapticsLike {
  impactAsync?: (style?: unknown) => Promise<void>;
  notificationAsync?: (type?: unknown) => Promise<void>;
  ImpactFeedbackStyle?: { Light?: unknown; Medium?: unknown; Heavy?: unknown };
  NotificationFeedbackType?: { Success?: unknown; Warning?: unknown; Error?: unknown };
}

// Metro resolves this require at bundle time; it is wrapped so any throw
// (unavailable module, web stub) is swallowed rather than crashing a tap.
declare function require(name: string): unknown;

let cached: HapticsLike | null | undefined;

function haptics(): HapticsLike | null {
  if (cached !== undefined) return cached;
  try {
    cached = require("expo-haptics") as HapticsLike;
  } catch {
    cached = null;
  }
  return cached;
}

/** Haptics are suppressed on web and whenever Reduce Motion is on. */
function enabled(): boolean {
  return Platform.OS !== "web" && !isReduceMotionNow();
}

/** Light tick — a single score key tap, a chip selection. */
export function tapTick(): void {
  if (!enabled()) return;
  const h = haptics();
  try {
    void h?.impactAsync?.(h.ImpactFeedbackStyle?.Light)?.catch?.(() => {});
  } catch {
    // Native engine unavailable — ignore.
  }
}

/** Success buzz — a hole or round completed. */
export function success(): void {
  if (!enabled()) return;
  const h = haptics();
  try {
    void h?.notificationAsync?.(h.NotificationFeedbackType?.Success)?.catch?.(() => {});
  } catch {
    // Native engine unavailable — ignore.
  }
}

export const haptic = { tapTick, success } as const;
