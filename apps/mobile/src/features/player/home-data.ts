import { useCallback, useEffect, useState } from "react";
import type { Booking, Profile, Round, TeeTimeSlot } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { useCachedResource } from "../../lib/resource-cache";
import { clubTodayISO } from "../../lib/club-time";

/** Club-local (Lagos) date as YYYY-MM-DD (matches backend tee-time queries). */
export function todayISO(d = new Date()): string {
  return clubTodayISO(d);
}

function parseDate(iso?: string | null): Date | null {
  if (!iso) return null;
  // A bare calendar date ("2026-05-07", a tee/round date) is a club-local
  // day, not UTC midnight: parsed as UTC it shows as the previous day on any
  // phone west of UTC. Build it as a local date instead.
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  if (day) return new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3]));
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function dayOfMonth(iso?: string | null): string {
  const d = parseDate(iso);
  return d ? String(d.getDate()).padStart(2, "0") : "—";
}

export function monthShort(iso?: string | null): string {
  const d = parseDate(iso);
  return d ? d.toLocaleDateString("en-GB", { month: "short" }) : "—";
}

export function dateLabel(iso?: string | null): string {
  const d = parseDate(iso);
  return d ? d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "—";
}

export interface HomeData {
  loading: boolean;
  profile: Profile | null;
  hero: Booking | null;
  teeTimes: TeeTimeSlot[];
  bookings: Booking[];
  rounds: Round[];
  refresh: () => Promise<void>;
}

export function useHomeData(): HomeData {
  // `profile` comes straight from AuthProvider — it's already loaded and
  // kept alive at the app root, so reusing it here means switching tabs
  // (which fully remounts this screen via router.replace) never flashes
  // back to a blank/default profile while a redundant me() re-fetches it.
  const { profile, refreshProfile } = useAuth();
  const [loading, setLoading] = useState(true);
  const [hero, setHero] = useCachedResource<Booking | null>("home:hero", null);
  const [teeTimes, setTeeTimes] = useCachedResource<TeeTimeSlot[]>("home:teeTimes", []);
  const [bookings, setBookings] = useCachedResource<Booking[]>("home:bookings", []);
  const [rounds, setRounds] = useCachedResource<Round[]>("home:rounds", []);

  const refresh = useCallback(async () => {
    const api = client();
    const [slots, mine, active, recent] = await Promise.all([
      api.getTeeTimesForDate(todayISO()).catch(() => []),
      // From today, so a tee time stays on Home for the rest of its day.
      api.getMyBookingsFrom(clubTodayISO()).catch(() => []),
      api.getActiveBooking().catch(() => null),
      api.getRounds(1, 5).catch(() => []),
    ]);
    void refreshProfile();
    setTeeTimes(slots);
    setBookings(mine);
    setHero(active);
    setRounds(recent ?? []);
    setLoading(false);
  }, [refreshProfile]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { loading, profile, hero, teeTimes, bookings, rounds, refresh };
}
