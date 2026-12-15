import { useCallback, useEffect, useState } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";

export type NotificationPrefs = Record<string, boolean>;

const KEY = "tyb:notification_prefs";

const DEFAULTS: NotificationPrefs = {
  booking: true,
  invites: true,
  reminders: true,
  promo: false,
  push: true,
};

/**
 * Maps a backend notification `type` (see notification_type= call sites
 * across apps/api/src/modules/**\/service.py) to one of the 4 preferences
 * categories above. There's no server-side notion of these categories —
 * turning a category off filters what this device *shows* in the
 * notifications list, it does not stop the backend from sending push
 * notifications for it.
 */
const TYPE_TO_CATEGORY: Record<string, keyof typeof DEFAULTS> = {
  payment_confirmed: "booking",
  tee_time_booking: "booking",
  tee_time_booking_expired: "booking",
  membership_activated: "booking",
  round_invitation: "invites",
  connection_request: "invites",
  connection_accepted: "invites",
  tournament_registration: "invites",
  tournament_registration_status: "invites",
  tournament_assignment: "invites",
  tournament_scoring_scope_updated: "reminders",
  tee_time_reminder: "reminders",
  round_started: "reminders",
  membership_expiry_reminder: "reminders",
  round_update: "reminders",
  score_update: "reminders",
  live_score: "reminders",
  tournament_live_score: "reminders",
  round_completed: "reminders",
  club_news: "promo",
};

/** Whether a notification of this backend `type` should show on this device. */
export function isNotificationVisible(type: string | undefined, prefs: NotificationPrefs): boolean {
  const category = type ? TYPE_TO_CATEGORY[type] : undefined;
  if (!category) return true;
  return prefs[category] ?? true;
}

/** True when the user has OS push switched on (default). Read before
 *  registering the device token so an opt-out survives restarts. */
export async function isPushEnabled(): Promise<boolean> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    if (!raw) return true;
    const parsed = JSON.parse(raw) as Partial<NotificationPrefs>;
    return parsed.push ?? true;
  } catch {
    return true;
  }
}

/** Load + persist notification preferences in AsyncStorage. */
export function useNotificationPrefs() {
  const [prefs, setPrefs] = useState<NotificationPrefs>(DEFAULTS);

  useEffect(() => {
    AsyncStorage.getItem(KEY)
      .then((raw) => {
        if (!raw) return;
        try {
          const parsed = JSON.parse(raw) as Partial<NotificationPrefs>;
          setPrefs((prev) => ({ ...prev, ...parsed }) as NotificationPrefs);
        } catch {
          // corrupt cache — fall back to defaults
        }
      })
      .catch(() => {});
  }, []);

  const setPref = useCallback((id: string, value: boolean) => {
    setPrefs((prev) => {
      const next = { ...prev, [id]: value };
      AsyncStorage.setItem(KEY, JSON.stringify(next)).catch(() => {});
      return next;
    });
  }, []);

  return { prefs, setPref };
}
