import { useCallback, useEffect, useRef } from "react";
import { AppState } from "react-native";
import { useFocusEffect } from "expo-router";

/**
 * Keeps a screen's data fresh without the player doing anything: reloads
 * when the screen comes back into view (not on first mount, which loads
 * anyway), when the app returns to the foreground, and — for busy screens
 * like the tee sheet — every `intervalMs` while the screen is open.
 * Pair with the Screen's `onRefresh` for pull-down refresh.
 */
export function useAutoRefresh(reload: () => unknown, options: { intervalMs?: number } = {}) {
  const { intervalMs } = options;
  const latest = useRef(reload);
  useEffect(() => {
    latest.current = reload;
  });
  const focused = useRef(false);
  const seen = useRef(false);

  useFocusEffect(
    useCallback(() => {
      focused.current = true;
      if (seen.current) void latest.current();
      seen.current = true;
      const timer = intervalMs
        ? setInterval(() => {
            if (AppState.currentState === "active") void latest.current();
          }, intervalMs)
        : null;
      return () => {
        focused.current = false;
        if (timer) clearInterval(timer);
      };
    }, [intervalMs]),
  );

  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active" && focused.current) void latest.current();
    });
    return () => sub.remove();
  }, []);
}
