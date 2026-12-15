import { useEffect, useState } from "react";
import { AccessibilityInfo } from "react-native";

let current = false;
const listeners = new Set<(value: boolean) => void>();
let subscribed = false;

function subscribe() {
  if (subscribed) return;
  subscribed = true;
  AccessibilityInfo.isReduceMotionEnabled()
    .then((value) => {
      current = value;
      listeners.forEach((l) => l(value));
    })
    .catch(() => {});
  AccessibilityInfo.addEventListener("reduceMotionChanged", (value) => {
    current = value;
    listeners.forEach((l) => l(value));
  });
}

/** Synchronous read of the current "Reduce Motion" state, for non-React code
 *  (e.g. the haptics helper) that can't call the hook. Starts the shared OS
 *  subscription on first call so the value tracks the setting thereafter. */
export function isReduceMotionNow(): boolean {
  subscribe();
  return current;
}

/** True while the OS "Reduce Motion" setting is on. Motion should then fall
 *  back to gentle opacity changes: no scaling, sliding or springing. One
 *  shared OS subscription, however many components ask. */
export function useReduceMotion(): boolean {
  const [value, setValue] = useState(current);
  useEffect(() => {
    subscribe();
    listeners.add(setValue);
    return () => {
      listeners.delete(setValue);
    };
  }, []);
  return value;
}
