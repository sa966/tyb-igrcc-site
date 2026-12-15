import { membershipNo } from "../../lib/labels";
import { useCallback, useEffect, useRef, useState } from "react";
import type { StarterBooking } from "@tyb/schema";
import type { ChipTone } from "@tyb/ui-native";
import { semantic } from "@tyb/tokens";
import { client } from "../../lib/client";
import { loadErrorMessage } from "../../lib/load-error";
import { useAutoRefresh } from "../../lib/use-auto-refresh";
import { DEFAULT_CHECK_IN_RULES, type CheckInRules, type StarterStatus } from "./check-in-state";

/** "07:00:00" → "07:00" */
export function formatTeeTime(teeTime?: string | null): string {
  if (!teeTime) return "—";
  return teeTime.slice(0, 5);
}

/** Best display name for a starter-booking row. */
export function starterDisplayName(b: StarterBooking): string {
  const full = [b.first_name, b.last_name].filter(Boolean).join(" ").trim();
  if (full) return full;
  const full2 = [b.account_first_name, b.account_last_name].filter(Boolean).join(" ").trim();
  if (full2) return full2;
  return b.username || membershipNo(b.tybid) || b.email || "Guest";
}

export function starterContactLine(b: StarterBooking): string {
  return [membershipNo(b.tybid), b.username, b.phone_number, b.email].filter(Boolean).join(" · ") || "No contact info";
}

/** The club's check-in window, loaded once per screen (defaults until it arrives). */
export function useCheckInRules(): CheckInRules {
  const [rules, setRules] = useState<CheckInRules>(DEFAULT_CHECK_IN_RULES);
  useEffect(() => {
    let active = true;
    client()
      .getBookingSettings()
      .then((s) => {
        if (!active || !s) return;
        setRules({
          opensMinutesBefore: s.check_in_opens_minutes_before ?? DEFAULT_CHECK_IN_RULES.opensMinutesBefore,
          closesMinutesAfter: s.check_in_closes_minutes_after ?? DEFAULT_CHECK_IN_RULES.closesMinutesAfter,
        });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  return rules;
}

export {
  DEFAULT_CHECK_IN_RULES,
  checkInOpensAt,
  starterStatus,
  type CheckInRules,
  type StarterStatus,
} from "./check-in-state";
/** Label + colours for each state, shared by the starter screens. */
export const STARTER_STATUS_STYLE: Record<
  StarterStatus,
  { label: string; chip: ChipTone; bar: string }
> = {
  upcoming: { label: "Upcoming", chip: "queued", bar: semantic.colors.borderLight },
  ready: { label: "Ready", chip: "brand", bar: semantic.colors.success },
  "checked-in": { label: "Checked in", chip: "paid", bar: semantic.colors.success },
  used: { label: "Used", chip: "muted", bar: semantic.colors.textMuted },
  "no-show": { label: "No-show", chip: "danger", bar: semantic.colors.danger },
  blocked: { label: "Needs attention", chip: "unpaid", bar: semantic.colors.warning },
};

export function eligibilityLabel(reasons: string[]): string {
  const map: Record<string, string> = {
    booking_not_confirmed: "Booking is not confirmed",
    payment_not_recorded: "No payment recorded",
    payment_not_settled: "Payment is not settled",
  };
  return reasons.map((r) => map[r] ?? r).join(", ");
}

export interface StarterSheet {
  loading: boolean;
  rows: StarterBooking[];
  /** Last fetch failed (rows may be stale for this date, or empty). */
  error: string | null;
  refresh: () => Promise<void>;
}

export function useStarterSheet(teeDate: string): StarterSheet {
  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState<StarterBooking[]>([]);
  const [error, setError] = useState<string | null>(null);
  // Which date `rows` belong to — a failed fetch for a different date must
  // not keep showing the previous date's sheet.
  const rowsDateRef = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    const api = client();
    try {
      const list = await api.getStarterBookings({ tee_date: teeDate });
      rowsDateRef.current = teeDate;
      setRows(list);
      setError(null);
    } catch (e) {
      if (rowsDateRef.current !== teeDate) {
        rowsDateRef.current = teeDate;
        setRows([]);
      }
      setError(loadErrorMessage(e));
    } finally {
      setLoading(false);
    }
  }, [teeDate]);

  useEffect(() => {
    void (async () => {
      await refresh();
    })();
  }, [refresh]);
  // On focus (check-in, pushed from the tee sheet, changes these rows) and
  // every 30s: the starter desk watches the sheet fill up live.
  useAutoRefresh(refresh, { intervalMs: 30_000 });

  return { loading, rows, error, refresh };
}
