import * as Haptics from "expo-haptics";

/** Fire-and-forget haptics that never throw and no-op where unsupported
 *  (web, older devices, simulators). Safe to call from any handler. */
function run(p: () => Promise<unknown>): void {
  try {
    void p().catch(() => {});
  } catch {
    // Haptics unavailable — ignore.
  }
}

export const haptics = {
  /** A light tick confirming a tap registered (e.g. a score entered). */
  tap: () => run(() => Haptics.selectionAsync()),
  /** A firmer thud when a primary action is pressed. */
  press: () => run(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light)),
  /** The system "success" pattern — a save went through. */
  success: () => run(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success)),
  /** The system "error" pattern — a save was rejected. */
  error: () => run(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error)),
};
