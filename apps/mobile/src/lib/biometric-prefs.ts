import { useCallback, useEffect, useState } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as LocalAuthentication from "./safe-local-authentication";

const KEY = "tyb:biometric_enabled";
const ASKED_KEY = "tyb:biometric_asked";

export async function isBiometricEnabled(): Promise<boolean> {
  return (await AsyncStorage.getItem(KEY)) === "1";
}

export async function setBiometricEnabled(enabled: boolean): Promise<void> {
  await AsyncStorage.setItem(KEY, enabled ? "1" : "0");
}

/** Whether we've already offered the opt-in prompt once — avoids nagging on
 *  every login for someone who dismissed it or whose device has no biometrics. */
export async function hasAskedAboutBiometric(): Promise<boolean> {
  return (await AsyncStorage.getItem(ASKED_KEY)) === "1";
}

export async function markAskedAboutBiometric(): Promise<void> {
  await AsyncStorage.setItem(ASKED_KEY, "1");
}

/** Drives a Settings toggle: reports whether the device even has biometrics
 *  enrolled (so the row can disable itself when there's nothing to turn on
 *  yet — but stays visible, with an explanation, rather than vanishing
 *  outright and leaving the feature undiscoverable), the current on/off
 *  state, and a setter that re-verifies with a live biometric check before
 *  persisting — same safeguard the login-time opt-in uses, so a stale
 *  enrollment can never lock someone out silently. */
export function useBiometricPref() {
  const [enabled, setEnabled] = useState(false);
  const [hasHardware, setHasHardware] = useState(false);
  const [enrolled, setEnrolled] = useState(false);

  useEffect(() => {
    isBiometricEnabled().then(setEnabled).catch(() => {});
    LocalAuthentication.hasHardwareAsync()
      .then((ok) => {
        setHasHardware(ok);
        return ok ? LocalAuthentication.isEnrolledAsync() : false;
      })
      .then(setEnrolled)
      .catch(() => {});
  }, []);

  const available = hasHardware && enrolled;

  const setEnabledChecked = useCallback(async (next: boolean) => {
    if (next) {
      const result = await LocalAuthentication.authenticateAsync({
        promptMessage: "Confirm it's you to enable quick unlock",
      });
      if (!result.success) return;
    }
    await setBiometricEnabled(next);
    setEnabled(next);
  }, []);

  return { enabled, available, hasHardware, enrolled, setEnabled: setEnabledChecked };
}
