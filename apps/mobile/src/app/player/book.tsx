import React, { useCallback, useEffect, useRef, useState } from "react";
import { ScrollView, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { BellPlus, CalendarX, Construction, Lock, Sun, Sunset, Sunrise } from "lucide-react-native";
import { BottomAction, Button, Chip, dialog, EmptyState, FillBar, IconButton, Pressable, Text, BackButton } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { SlotPeriod, TeeTimeQuote, TeeTimeSlot, Weekday, WeeklySchedule } from "@tyb/schema";
import { formatNaira } from "@tyb/config";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { todayISO } from "../../features/player/home-data";
import { setPendingBooking } from "../../features/booking/store";
import { RoleScreen } from "../../components/role-screen";
import { isClubTimeInFuture, parseClubDateTime } from "../../lib/club-time";
import { BookLaterDialog } from "../../features/notifications/book-later-dialog";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { describeError } from "../../lib/errors";
import { useAutoRefresh } from "../../lib/use-auto-refresh";
import { WhatsAppFab } from "../../components/whatsapp-fab";
import { profileGender, saveGender, slotBand, type Gender } from "../../lib/gender";

const periods: { id: SlotPeriod; label: string; icon: typeof Sun }[] = [
  { id: "morning", label: "Morning", icon: Sunrise },
  { id: "afternoon", label: "Afternoon", icon: Sun },
  { id: "evening", label: "Evening", icon: Sunset },
];

const WEEKDAY_KEYS: Weekday[] = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];

function nextDays(count: number): { iso: string; weekday: string; weekdayKey: Weekday; day: string; label?: string }[] {
  const out: { iso: string; weekday: string; weekdayKey: Weekday; day: string; label?: string }[] = [];
  for (let i = 0; i < count; i += 1) {
    const d = new Date();
    d.setDate(d.getDate() + i);
    out.push({
      iso: todayISO(d),
      weekday: d.toLocaleDateString("en-GB", { weekday: "short" }),
      weekdayKey: WEEKDAY_KEYS[d.getDay()],
      day: String(d.getDate()).padStart(2, "0"),
      label: i === 0 ? "Today" : i === 1 ? "Tomorrow" : undefined,
    });
  }
  return out;
}

/** The strip day to open on for a `?date=YYYY-MM-DD` link (e.g. from a
 *  booking reminder): that day if it's in the strip, otherwise the nearest. */
function initialDay(days: { iso: string }[], requested: string | undefined): string {
  if (!requested || !/^\d{4}-\d{2}-\d{2}$/.test(requested)) return days[0].iso;
  if (requested <= days[0].iso) return days[0].iso;
  const last = days[days.length - 1].iso;
  if (requested >= last) return last;
  return days.find((d) => d.iso === requested)?.iso ?? days[0].iso;
}

export default function BookScreen() {
  const { workspace, profile, refreshProfile } = useAuth();
  const gender = profileGender(profile);
  // Ladies' morning: men see the slot but can't pick it; golfers with no
  // gender on file are asked once (saved to their profile) when they tap it.
  const reservedFor = (t: TeeTimeSlot) => slotBand(t).womenOnly && gender === "male";
  // Tee times open for booking booking_window_days (2 = 48h) before they start.
  const [windowDays, setWindowDays] = useState(0);
  // Daily cut-off per weekday ("saturday" -> "11:50"): after it, golfers can't book that day.
  const [cutoffs, setCutoffs] = useState<Record<string, string>>({});
  useEffect(() => {
    client()
      .getBookingSettings()
      .then((b) => {
        setWindowDays(Number(b.booking_window_days) || 0);
        setCutoffs(b.booking_closes_at ?? {});
      })
      .catch(() => {});
  }, []);
  /** The cut-off time ("11:50") when booking for this tee time's day has closed, else null. */
  const closedAtFor = (t: TeeTimeSlot): string | null => {
    const weekday = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"][new Date(`${t.date.slice(0, 10)}T00:00:00Z`).getUTCDay()];
    const cutoff = weekday ? cutoffs[weekday] : undefined;
    const at = cutoff ? parseClubDateTime(t.date, cutoff) : null;
    return at && Date.now() >= at.getTime() ? cutoff ?? null : null;
  };
  /** Club-local "YYYY-MM-DDTHH:MM" this tee time opens for booking, or null when bookable now. */
  const opensAtFor = (t: TeeTimeSlot): string | null => {
    const at = windowDays > 0 ? parseClubDateTime(t.date, t.start_time) : null;
    const opens = at ? at.getTime() - windowDays * 86_400_000 : 0;
    return opens > Date.now() ? new Date(opens + 3_600_000).toISOString().slice(0, 16) : null; // +1h = Lagos
  };
  const canAutoSelect = (t: TeeTimeSlot) => (!slotBand(t).womenOnly || gender === "female") && !opensAtFor(t) && !closedAtFor(t);
  const params = useLocalSearchParams<{ date?: string }>();
  const [days] = useState(() => nextDays(7));
  const [date, setDate] = useState(() => initialDay(days, params.date));
  // A new ?date= while this screen is already open (another reminder tap).
  const [lastParamDate, setLastParamDate] = useState(params.date);
  if (params.date !== lastParamDate) {
    setLastParamDate(params.date);
    setDate(initialDay(days, params.date));
  }
  const [remindOpen, setRemindOpen] = useState(false);
  const [period, setPeriod] = useState<SlotPeriod>("morning");
  const [slots, setSlots] = useState<TeeTimeSlot[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // A failed tee-time fetch — shown with Retry, never as "No tee times".
  const [slotsError, setSlotsError] = useState<string | null>(null);
  const [slotsReloadKey, setSlotsReloadKey] = useState(0);

  // Weekdays the course is closed (admin tee-time settings, e.g. Monday
  // maintenance) are greyed out and can't be picked. If the screen opens on
  // one (today is closed) it shows the closed message instead of tee times.
  const [schedule, setSchedule] = useState<WeeklySchedule | null>(null);
  useEffect(() => {
    client().getWeeklySchedule().then(setSchedule).catch(() => setSchedule(null));
  }, []);
  const closedReasonFor = (iso: string): string | null => {
    const d = days.find((x) => x.iso === iso);
    const entry = d && schedule?.[d.weekdayKey];
    if (!entry || entry.is_open) return null;
    return entry.closed_reason || "Course maintenance";
  };
  const closedReason = closedReasonFor(date);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setSlotsError(null);
    client()
      .getTeeTimesForDate(date)
      .then((list) => {
        if (!active) return;
        setSlots(list);
        const first = list.find((s) => s.is_available && s.booked < s.capacity && canAutoSelect(s));
        setSelected(first?.id ?? null);
      })
      .catch((e) => {
        if (!active) return;
        setSlots([]);
        setSlotsError(loadErrorMessage(e));
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
    // Auto-select reads the current gender; a gender change mustn't refetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, slotsReloadKey]);

  // Background/pull refresh: keep the sheet and selection on screen, only drop a
  // selection that has since filled up; ignore a failure (the old sheet stays).
  const dateRef = useRef(date);
  useEffect(() => {
    dateRef.current = date;
  }, [date]);
  const load = useCallback(
    () =>
      client()
        .getTeeTimesForDate(date)
        .then((list) => {
          if (dateRef.current !== date) return;
          setSlots(list);
          setSlotsError(null);
          setSelected((cur) => (list.some((s) => s.id === cur && s.is_available && s.booked < s.capacity) ? cur : null));
        })
        .catch(() => {}),
    [date],
  );
  useAutoRefresh(load, { intervalMs: 60_000 });

  useEffect(() => {
    setSelected(null);
  }, [period]);

  // Land on the first period that still has tee times (e.g. Afternoon once
  // the morning has passed) whenever the day's slots load.
  useEffect(() => {
    if (loading) return;
    const ahead = slots.filter((s) => !s.start_time || isClubTimeInFuture(date, s.start_time));
    const first = periods.find((p) => ahead.some((s) => (s.time_slot ?? "morning") === p.id));
    if (first) setPeriod((current) => (ahead.some((s) => s.time_slot === current) ? current : first.id));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slots, loading, date]);

  // Tee times still ahead, judged on the club's clock (Lagos), not the
  // phone's: a phone in another time zone would hide or show the wrong ones.
  const upcoming = slots.filter((s) => !s.start_time || isClubTimeInFuture(date, s.start_time));
  // Only offer periods the tee sheet actually has (e.g. no Evening when the
  // last tee time is 17:30).
  const periodsWithSlots = periods.filter((p) => upcoming.some((s) => (s.time_slot ?? "morning") === p.id));
  const shownPeriods = periodsWithSlots.length > 0 ? periodsWithSlots : periods.filter((p) => p.id !== "evening");
  const visible = upcoming.filter((s) => !s.time_slot || s.time_slot === period);
  const sel = visible.find((s) => s.id === selected && !reservedFor(s) && !opensAtFor(s) && !closedAtFor(s));

  function askGenderFor(slot: TeeTimeSlot) {
    async function answer(g: Gender) {
      try {
        await saveGender(g);
        await refreshProfile();
      } catch (e) {
        dialog.alert("Couldn't save", describeError(e), [{ text: "OK" }], { tone: "danger" });
        return;
      }
      if (g === "female") setSelected(slot.id);
      else dialog.alert("Reserved for Ladies' morning", "This tee time is for women only. Pick another tee time.", [{ text: "OK" }], { tone: "info" });
    }
    dialog.alert(
      "Ladies' morning",
      "This tee time is reserved for women. Tell us your gender to continue — we'll save it to your profile.",
      [
        { text: "Female", onPress: () => void answer("female") },
        { text: "Male", onPress: () => void answer("male") },
        { text: "Cancel", style: "cancel" },
      ],
    );
  }
  const selId = sel?.id;

  // Server-side quote for the booker's own seat (their member/non-member
  // rate). Other players are added on Confirm booking, each at their own rate.
  const players = 1;
  const [quote, setQuote] = useState<TeeTimeQuote | null>(null);
  useEffect(() => {
    if (!selId) return; // a stale quote is ignored below (quoteFresh)
    let active = true;
    client()
      .getTeeTimeQuote(selId, players)
      .then((q) => active && setQuote(q))
      .catch(() => active && setQuote(null));
    return () => {
      active = false;
    };
  }, [selId, players]);
  const quoteFresh = quote && quote.tee_time_id === selId && quote.players_count === players ? quote : null;
  const price = quoteFresh ? quoteFresh.total : sel ? (sel.price ?? 0) * players : 0;
  const freeCancelHours = quote?.cancellation_policy?.free_cancellation_hours ?? 24;
  const holdMinutes = quote?.payment_hold_minutes;
  // Tee times open for booking a set time ahead (48h); "today 08:00", "Fri 08:00".
  const opensLabel = (iso: string) => {
    const d = days.find((x) => x.iso === iso.slice(0, 10));
    return `${d ? (d.label?.toLowerCase() ?? d.weekday) : iso.slice(0, 10)} ${iso.slice(11, 16)}`;
  };
  const opensIso = quoteFresh?.booking_opens_at ?? null;
  const opensAt = opensIso ? opensLabel(opensIso) : null;
  const dayLabel = days.find((d) => d.iso === date);

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="book"
      onRefresh={load}
      overlay={
        // Clears the Book button bar (when shown) and the tab bar.
        <WhatsAppFab bottomOffset={closedReason ? 110 : 190} message="Hi TYB Golf, I need help booking a tee time." />
      }
      footer={closedReason ? undefined : (
        <BottomAction hint={opensAt ? "Tap the bell to get a reminder when booking opens." : holdMinutes ? `Card bookings hold your seats for ${holdMinutes} minutes while you pay.` : "Your seats are held briefly while you pay."} style={{ paddingBottom: 8 }}>
          <Button
            label={opensAt ? `Booking opens ${opensAt}` : sel ? `Continue · ${formatNaira(price)}` : "Select a tee time"}
            disabled={!sel || Boolean(opensAt)}
            onPress={() => {
              if (!sel) return;
              setPendingBooking({ slot: sel, players });
              router.push("/player/book-summary");
            }}
          />
        </BottomAction>
      )}
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.replace("/player")} />
          <Text variant="label" style={{ color: semantic.colors.text }}>Book a round</Text>
          <IconButton
            icon={BellPlus}
            label="Remind me to book"
            onPress={() => setRemindOpen(true)}
            background={semantic.colors.surface}
            color={semantic.colors.brand}
            style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }}
          />
        </View>

        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginTop: spacing.lgx }} contentContainerStyle={{ gap: spacing.mdg }}>
          {days.map((d) => {
            const closed = closedReasonFor(d.iso) != null;
            const active = d.iso === date && !closed;
            return (
              <Pressable
                key={d.iso}
                accessibilityRole="button"
                accessibilityLabel={closed ? `${d.weekday} ${d.day}, closed` : undefined}
                accessibilityState={{ selected: active, disabled: closed }}
                disabled={closed}
                onPress={() => setDate(d.iso)}
                style={{ width: 54, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : closed ? semantic.colors.surfaceMuted : semantic.colors.surface, paddingVertical: spacing.mdg, alignItems: "center", opacity: closed ? 0.5 : 1 }}
              >
                <Text variant="caption" style={{ textTransform: "uppercase", color: active ? semantic.colors.textInverseMuted : semantic.colors.textMuted }}>
                  {d.weekday}
                </Text>
                <Text font="display" style={{ fontSize: 19, fontWeight: "800", color: active ? semantic.colors.textInverse : semantic.colors.text }}>
                  {d.day}
                </Text>
                {closed ? (
                  <Text variant="meta" style={{ fontSize: 8.5, fontWeight: "700", color: semantic.colors.textMuted }}>
                    Closed
                  </Text>
                ) : d.label ? (
                  <Text variant="meta" style={{ fontSize: 8.5, color: active ? semantic.colors.textInverseMuted : semantic.colors.textMuted }}>
                    {d.label}
                  </Text>
                ) : null}
              </Pressable>
            );
          })}
        </ScrollView>

        {closedReason ? (
          <View style={{ marginTop: spacing.xl5 }}>
            <EmptyState
              icon={Construction}
              iconTone="muted"
              title={`Course closed – ${closedReason}`}
              hint={`No tee times on ${dayLabel?.label === "Today" ? "today" : `${dayLabel?.weekday ?? "this day"} ${dayLabel?.day ?? ""}`.trim()}. Pick another day to book.`}
            />
          </View>
        ) : (
        <>
        <View style={{ flexDirection: "row", gap: spacing.xs, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, padding: spacing.xs, marginTop: spacing.lgx }}>
          {shownPeriods.map((p) => {
            const active = period === p.id;
            return (
              <Pressable
                key={p.id}
                accessibilityRole="button"
                onPress={() => setPeriod(p.id)}
                style={{ flex: 1, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.smd, borderRadius: radius.lg, paddingVertical: spacing.mdg, backgroundColor: active ? semantic.colors.surface : "transparent", ...(active ? { shadowOpacity: 0.08, shadowRadius: 4, shadowOffset: { width: 0, height: 1 } } : {}) }}
              >
                <p.icon size={14} strokeWidth={2.5} color={active ? semantic.colors.brand : semantic.colors.textMuted} />
                <Text variant="meta" style={{ fontWeight: "700", color: active ? semantic.colors.text : semantic.colors.textMuted }}>{p.label}</Text>
              </Pressable>
            );
          })}
        </View>

        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, marginTop: spacing.lgx }}>
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.6, fontWeight: "700" }}>
            {loading ? "Loading tee times…" : slotsError ? "Tee times unavailable" : `${visible.length} tee times`}
          </Text>
          <View style={{ flex: 1 }} />
          <Text variant="caption" tone="textMuted">Add players on the next step</Text>
        </View>
        <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.smd }}>
          Free cancellation up to {freeCancelHours}h before tee time — refunded to your wallet.
        </Text>
        </>
        )}
      </View>

      {closedReason ? null : (
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.mdg, paddingBottom: spacing.xl5, gap: spacing.mdg }}>
        {slotsError && !loading ? (
          <ErrorState
            compact
            title="Couldn't load tee times"
            message={slotsError}
            onRetry={() => setSlotsReloadKey((k) => k + 1)}
          />
        ) : visible.length === 0 && !loading ? (
          <EmptyState
            icon={CalendarX}
            iconTone="muted"
            title={loading ? "Loading tee times…" : `No ${period} tee times`}
            hint={loading ? undefined : "Try another time of day or a different date."}
            compact
          />
        ) : (
          visible.map((t) => {
          const full = t.booked >= t.capacity;
          const isSel = t.id === selected;
          const band = slotBand(t);
          const reserved = reservedFor(t);
          const opens = opensAtFor(t);
          const closedAt = closedAtFor(t);
          const enabled = t.is_available && !reserved && !opens && !closedAt;
          return (
            <Pressable
              key={t.id}
              accessibilityRole="button"
              accessibilityState={{ selected: isSel, disabled: !enabled }}
              disabled={!enabled}
              onPress={() => (band.womenOnly && !gender ? askGenderFor(t) : setSelected(t.id))}
              style={{
                borderRadius: 24,
                borderWidth: 1,
                borderColor: isSel ? semantic.colors.brand : semantic.colors.borderLight,
                backgroundColor: semantic.colors.surface,
                padding: spacing.lgx,
                opacity: enabled ? 1 : 0.55,
                ...(isSel ? { shadowColor: semantic.colors.brand, shadowOpacity: 0.12, shadowRadius: 8, shadowOffset: { width: 0, height: 2 } } : {}),
              }}
            >
              <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.lgx }}>
                <View>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs }}>
                    {opens || closedAt ? <Lock size={16} strokeWidth={2.6} color={semantic.colors.textMuted} /> : null}
                    <Text font="display" style={{ fontSize: 24, fontWeight: "800", color: opens || closedAt ? semantic.colors.textMuted : semantic.colors.text }}>{t.start_time.slice(0, 5)}</Text>
                  </View>
                  <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 0.6, marginTop: 2 }}>
                    {t.duration_minutes ?? 15}-min slot
                  </Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{t.name ?? "Golf Course"}</Text>
                  {band.label ? <Chip tone={band.womenOnly ? "accent" : "muted"} label={band.label} style={{ marginTop: spacing.xs }} /> : null}
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.smd }}>
                    <View style={{ width: 64 }}>
                      <FillBar filled={t.booked} capacity={t.capacity} height={5} />
                    </View>
                    <Text variant="caption" style={{ fontWeight: "700", color: full ? semantic.colors.textMuted : semantic.colors.brand }}>
                      {full ? "Full" : `${t.capacity - t.booked} open`}
                    </Text>
                  </View>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{formatNaira(t.price ?? 0)}</Text>
                  <Text variant="caption" tone="textMuted">per player</Text>
                </View>
              </View>
              {reserved ? (
                <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.smd }}>Reserved for Ladies&apos; morning</Text>
              ) : closedAt ? (
                <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.smd }}>Booking closed at {closedAt}. See the starter at the course.</Text>
              ) : opens ? (
                <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.smd }}>Opens for booking {opensLabel(opens)}</Text>
              ) : null}
            </Pressable>
          );
        })
        )}
      </View>
      )}
      <BookLaterDialog visible={remindOpen} onClose={() => setRemindOpen(false)} defaultTargetDate={date} />
    </RoleScreen>
  );
}
