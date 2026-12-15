import { useCallback, useEffect, useRef, useState } from "react";
import { dialog } from "@tyb/ui-native";
import type { BookingReminder, NotificationPreferences, NotificationPreferencesUpdate } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { CATEGORIES } from "./categories";

/** What the screen shows before (or if) the server answers. */
const DEFAULT_PREFS: NotificationPreferences = {
  categories: CATEGORIES.map((c) => ({ key: c.key, label: c.label, description: null, push: true, in_app: true })),
  booking_nudge: { enabled: true, time: "08:00" },
};

/**
 * Server-side notification preferences (per-category push / in-app, and
 * the daily booking nudge). Changes apply on screen immediately and are
 * saved in the background; a failed save rolls back and says why.
 */
export function useNotificationPreferences() {
  const [prefs, setPrefs] = useState<NotificationPreferences>(DEFAULT_PREFS);
  const [loaded, setLoaded] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const saving = useRef(0);

  useEffect(() => {
    let cancelled = false;
    client()
      .getNotificationPreferences()
      .then((p) => {
        if (cancelled || !p) return;
        setPrefs({
          categories: p.categories?.length ? p.categories : DEFAULT_PREFS.categories,
          booking_nudge: p.booking_nudge ?? DEFAULT_PREFS.booking_nudge,
        });
      })
      .catch(() => !cancelled && setUnavailable(true))
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, []);

  // Mirror of the latest prefs so a change can compute its payload (and its
  // rollback point) without depending on when React runs state updaters.
  const latest = useRef(prefs);
  useEffect(() => {
    latest.current = prefs;
  }, [prefs]);

  const update = useCallback(
    (
      change: (prev: NotificationPreferences) => NotificationPreferences,
      payload: NotificationPreferencesUpdate,
    ) => {
      const before = latest.current;
      const next = change(before);
      latest.current = next;
      setPrefs(next);
      const ticket = ++saving.current;
      client()
        .updateNotificationPreferences(payload)
        .catch((e) => {
          // Only roll back if no newer change has been made since.
          if (ticket === saving.current) {
            latest.current = before;
            setPrefs(before);
          }
          dialog.alert("Couldn't save your notification settings", describeError(e), undefined, { tone: "danger" });
        });
    },
    [],
  );

  const setCategory = useCallback(
    (key: string, channel: "push" | "in_app", value: boolean) =>
      update(
        (p) => ({
          ...p,
          categories: p.categories.map((c) => (c.key === key ? { ...c, [channel]: value } : c)),
        }),
        { categories: [{ key, [channel]: value }] },
      ),
    [update],
  );

  const setNudge = useCallback(
    (patch: Partial<NotificationPreferences["booking_nudge"]>) =>
      update((p) => ({ ...p, booking_nudge: { ...p.booking_nudge, ...patch } }), { booking_nudge: patch }),
    [update],
  );

  return { prefs, loaded, unavailable, setCategory, setNudge };
}

/** The golfer's pending "remind me to book" reminders. */
export function useBookingReminders() {
  const [reminders, setReminders] = useState<BookingReminder[]>([]);
  const [loaded, setLoaded] = useState(false);

  const reload = useCallback(async () => {
    try {
      const list = await client().getBookingReminders();
      setReminders((Array.isArray(list) ? list : []).filter((r) => r.status !== "cancelled"));
    } catch {
      // Endpoint unavailable — show nothing rather than an error row.
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await reload();
    })();
  }, [reload]);

  const remove = useCallback(
    async (id: string) => {
    const ok = await dialog.confirm({
      title: "Delete this reminder?",
      message: "You won't get the push to book.",
      confirmText: "Delete",
      destructive: true,
    });
    if (!ok) return;
    setReminders((prev) => prev.filter((r) => r.id !== id));
    try {
      await client().deleteBookingReminder(id);
    } catch (e) {
      void reload();
      dialog.alert("Couldn't delete the reminder", describeError(e), undefined, { tone: "danger" });
    }
    },
    [reload],
  );

  return { reminders, loaded, reload, remove };
}
