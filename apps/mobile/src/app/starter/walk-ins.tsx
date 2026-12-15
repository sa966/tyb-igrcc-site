import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Clock3, Search, UserPlus, Wallet } from "lucide-react-native";
import { BottomAction, Button, Chip, Field, Pressable, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Account, TeeTimeQuote, TeeTimeSlot } from "@tyb/schema";
import { formatNaira } from "@tyb/config";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { todayISO } from "../../features/player/home-data";
import { formatTeeTime } from "../../features/starter/home-data";
import { RoleScreen } from "../../components/role-screen";
import { membershipNo } from "../../lib/labels";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { serverErrorMessage } from "../../lib/errors";
import { parseClubDateTime } from "../../lib/club-time";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** Matches the API: the desk can book a slot up to an hour after it went off. */
const WALK_IN_GRACE_MS = 60 * 60_000;
const slotGone = (s: TeeTimeSlot) => {
  const at = parseClubDateTime(s.date, s.start_time);
  return at != null && at.getTime() + WALK_IN_GRACE_MS <= Date.now();
};

function dayShift(base: Date, offset: number): { iso: string; label: string } {
  const d = new Date(base);
  d.setDate(d.getDate() + offset);
  const iso = todayISO(d);
  return { iso, label: offset === 0 ? "Today" : offset === 1 ? "Tomorrow" : d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) };
}

export default function StarterWalkInsScreen() {
  const { workspace } = useAuth();
  const [base] = useState(() => new Date());
  const [date, setDate] = useState(() => todayISO());
  const [slots, setSlots] = useState<TeeTimeSlot[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [players, setPlayers] = useState(1);
  const [maxPlayers, setMaxPlayers] = useState(4);

  useEffect(() => {
    client()
      .getBookingSettings()
      .then((s) => setMaxPlayers(s.max_players_per_tee_time || 4))
      .catch(() => {});
  }, []);

  const [query, setQuery] = useState("");
  const [account, setAccount] = useState<Account | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [notes, setNotes] = useState("");
  const [autoCheckIn, setAutoCheckIn] = useState(true);

  const [loadingSlots, setLoadingSlots] = useState(true);
  // A failed tee-time fetch — shown with Retry, never as an empty sheet.
  const [slotsError, setSlotsError] = useState<string | null>(null);
  const [slotsReloadKey, setSlotsReloadKey] = useState(0);
  const [searching, setSearching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<{ ref: string; amount: number; checkedIn: boolean; name: string; teeTime: string; players: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoadingSlots(true);
    setSlotsError(null);
    client()
      .getTeeTimesForDate(date)
      .then((list) => {
        if (!active) return;
        setSlots(list);
        setSelected((prev) => prev ?? list.find((s) => s.is_available && s.booked < s.capacity && !slotGone(s))?.id ?? null);
      })
      .catch((e) => {
        if (!active) return;
        setSlots([]);
        setSlotsError(loadErrorMessage(e));
      })
      .finally(() => active && setLoadingSlots(false));
    return () => {
      active = false;
    };
  }, [date, slotsReloadKey]);

  // Background/pull refresh of the slots only (the walk-in form is untouched);
  // a failure keeps the sheet shown, and a selected slot that filled up is dropped.
  const dateRef = useRef(date);
  useEffect(() => {
    dateRef.current = date;
  }, [date]);
  const reloadSlots = useCallback(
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
  useAutoRefresh(reloadSlots, { intervalMs: 30_000 });

  async function doSearch(q: string) {
    if (!q.trim()) return;
    setSearching(true);
    try {
      const res = await client().searchAccounts(q.trim());
      setAccounts(res.data);
    } catch {
      setAccounts([]);
    } finally {
      setSearching(false);
    }
  }

  // Live suggestions as the starter types, instead of requiring an explicit
  // Search tap — debounced so every keystroke doesn't fire a request.
  useEffect(() => {
    if (account || !query.trim()) return;
    const t = setTimeout(() => void doSearch(query), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, account]);

  const slot = slots.find((s) => s.id === selected);
  // The server's own quote for this golfer (their seat at the member or
  // non-member price, extra walk-in seats at the non-member price): exactly
  // what the booking will take from their TYB wallet.
  const slotId = slot?.id;
  const accountId = account?.id;
  const quoteKey = slotId && accountId ? `${slotId}|${accountId}|${players}` : null;
  const [quoteState, setQuoteState] = useState<{ key: string; quote?: TeeTimeQuote; error?: string } | null>(null);
  useEffect(() => {
    if (!quoteKey || !slotId || !accountId) return;
    let live = true;
    client()
      .getTeeTimeQuote(slotId, players, [], accountId)
      .then((res) => live && setQuoteState({ key: quoteKey, quote: res }))
      .catch((e) => live && setQuoteState({ key: quoteKey, error: serverErrorMessage(e) ?? "Couldn't work out the price." }));
    return () => {
      live = false;
    };
  }, [quoteKey, slotId, accountId, players]);
  // Only the quote for the current golfer / slot / players counts.
  const quote = quoteState?.key === quoteKey ? quoteState.quote ?? null : null;
  const quoteError = quoteState?.key === quoteKey ? quoteState.error ?? null : null;
  const total = quote?.total ?? 0;
  const priceLines = quote
    ? (["member", "non_member", "override"] as const)
        .map((tier) => {
          const seats = quote.seats.filter((s) => s.price_tier === tier);
          if (!seats.length) return null;
          const label = tier === "member" ? "member" : tier === "non_member" ? "non-member" : "special rate";
          return `${seats.length} × ${formatNaira(seats[0].price)} ${label}`;
        })
        .filter(Boolean)
        .join(" + ")
    : "";


  const ready =
    slot != null &&
    account != null &&
    players >= 1 &&
    total > 0;

  const canSubmit = useMemo(() => ready && !submitting, [ready, submitting]);

  // The button gives no indication of *why* it's disabled otherwise —
  // picking a tee time alone looks like it should be enough.
  const noOpenSlots = !loadingSlots && !slotsError && !slots.some((s) => s.is_available && s.booked < s.capacity && !slotGone(s));
  const disabledReason: string | null = !slot
    ? loadingSlots
      ? "Loading tee times…"
      : noOpenSlots
      ? slots.length === 0
        ? "There are no tee times for this date."
        : "No open tee times left for this date (full or already gone off)."
      : "Select a tee time to continue."
    : !account
    ? "Search and select a golfer to continue."
    : quoteError
    ? quoteError
    : !quote
    ? "Working out the price…"
    : total <= 0
    ? "This tee time has no price set."
    : null;

  async function submit() {
    if (!slot) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await client().starterBook(slot.id, {
        ...(account ? { account_id: account.id } : {}),
        players_count: players,
        notes: notes.trim() || undefined,
        auto_check_in: autoCheckIn,
      });
      setResult({
        ref: res.booking.booking_reference,
        amount: res.booking.total_price,
        checkedIn: autoCheckIn,
        name: [res.booking.first_name, res.booking.last_name].filter(Boolean).join(" ") || "Golfer",
        teeTime: slot ? formatTeeTime(slot.start_time) : "",
        players,
      });
      setAccount(null);
      setQuery("");
      setNotes("");
      // The booked slot now has fewer seats left.
      setSlotsReloadKey((k) => k + 1);
    } catch (e) {
      setError(serverErrorMessage(e) ?? (e instanceof Error ? e.message : "Booking failed"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="walkins"
      onRefresh={reloadSlots}
      footer={
        result ? (
          <BottomAction hint="Paid from the golfer's TYB wallet.">
            <Button tone="brand" label="Done" onPress={() => setResult(null)} />
          </BottomAction>
        ) : (
          <BottomAction hint={disabledReason ?? "Books the tee time and takes the fee from the golfer's TYB wallet."}>
            <Button
              tone="accent"
              icon={UserPlus}
              label={slot ? `Book ${formatTeeTime(slot.start_time)}${total > 0 ? ` · ${formatNaira(total)}` : ""}` : noOpenSlots ? "No tee times available" : "Select a tee time"}
              disabled={!canSubmit}
              loading={submitting}
              onPress={() => void submit()}
            />
          </BottomAction>
        )
      }
    >
      {result ? (
        <View style={{ padding: spacing.xl, paddingTop: spacing.xl5, gap: spacing.lgx }}>
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 64, height: 64, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <UserPlus size={26} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text variant="display" style={{ fontSize: 22, color: semantic.colors.text }}>Walk-in booked</Text>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textAlign: "center" }}>
              {result.name} · Tee Time {result.teeTime}
            </Text>
            <Text variant="body" tone="textMuted" style={{ textAlign: "center" }}>
              {result.players} {result.players === 1 ? "player" : "players"} · {formatNaira(result.amount)} · Ref {result.ref}
            </Text>
            {result.checkedIn ? <Chip tone="online" label="Checked in" /> : <Chip tone="paid" label="Awaiting check-in" />}
          </View>
        </View>
      ) : (
        <>
          <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
              <BackButton onPress={() => router.replace("/starter")} />
              <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Walk-in booking</Text>
              <View style={{ width: backButtonSize() }} />
            </View>

            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginTop: spacing.lgx }} contentContainerStyle={{ gap: spacing.mdg }}>
              {[0, 1, 2].map((off) => {
                const d = dayShift(base, off);
                const active = d.iso === date;
                return (
                  <Pressable
                    key={d.iso}
                    accessibilityRole="button"
                    onPress={() => setDate(d.iso)}
                    style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : semantic.colors.surface, paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg }}
                  >
                    <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>{d.label}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>
          </View>

          <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl8, gap: spacing.lgx }}>
            <View style={{ gap: spacing.lgx }}>
              <Text style={{ fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>1. Tee time</Text>
              {loadingSlots ? (
                <Text variant="body" tone="textMuted">Loading tee times…</Text>
              ) : slotsError ? (
                <ErrorState compact title="Couldn't load tee times" message={slotsError} onRetry={() => setSlotsReloadKey((k) => k + 1)} />
              ) : slots.length === 0 ? (
                <View style={{ alignItems: "center", gap: spacing.smd, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.xl }}>
                  <Clock3 size={22} strokeWidth={2.4} color={semantic.colors.textMuted} />
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>No tee times for this date</Text>
                  <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
                    Walk-ins need a tee time. Ask an admin to open tee times for this date, then reload.
                  </Text>
                  <Button tone="outline" label="Reload tee times" onPress={() => setSlotsReloadKey((k) => k + 1)} />
                </View>
              ) : (
                // Was a fixed-height inner ScrollView, but a same-direction
                // ScrollView nested inside the page's own ScrollView fights
                // it for the scroll gesture and effectively freezes on iOS —
                // the page is already scrollable, so just lay the rows out
                // inline instead of giving them their own scroll container.
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd }}>
                  {slots.map((t) => {
                    const isSel = t.id === selected;
                    const gone = slotGone(t);
                    const full = !t.is_available || t.booked >= t.capacity || gone;
                    return (
                      <Pressable
                        key={t.id}
                        accessibilityRole="button"
                        accessibilityState={{ selected: isSel, disabled: full }}
                        accessibilityLabel={`${formatTeeTime(t.start_time)}, ${gone ? "passed" : full ? "full" : `${t.capacity - t.booked} places open`}`}
                        disabled={full}
                        onPress={() => setSelected(t.id)}
                        style={{ width: "31.5%", minHeight: 56, borderRadius: radius.lg, borderWidth: isSel ? 2 : 1, borderColor: isSel ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: isSel ? semantic.colors.brand : semantic.colors.surface, alignItems: "center", justifyContent: "center", opacity: full ? 0.4 : 1 }}
                      >
                        <Text style={{ fontSize: 17, fontWeight: "800", color: isSel ? semantic.colors.textInverse : semantic.colors.text }}>{formatTeeTime(t.start_time)}</Text>
                        <Text style={{ fontSize: 12, color: isSel ? "rgba(255,255,255,0.85)" : semantic.colors.textMuted }}>{full ? "Full" : `${t.capacity - t.booked} open`}</Text>
                      </Pressable>
                    );
                  })}
                </View>
              )}
            </View>

            <View style={{ gap: spacing.mdg }}>
              <Text style={{ fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>2. Golfer</Text>
                <View style={{ gap: spacing.mdg }}>
                  <Field
                    icon={Search}
                    label="Find member"
                    value={query}
                    onChangeText={(v) => {
                      setQuery(v);
                      if (!v.trim()) setAccounts([]);
                    }}
                    placeholder="Membership ID, name, phone or email"
                    autoCapitalize="none"
                    returnKeyType="search"
                    onSubmitEditing={() => void doSearch(query)}
                    trailing={
                      <Pressable accessibilityRole="button" onPress={() => void doSearch(query)}>
                        <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Search</Text>
                      </Pressable>
                    }
                  />
                  {searching ? <Text variant="caption" tone="textMuted">Searching…</Text> : null}
                  {!account && accounts.length > 0 ? (
                    <View style={{ gap: spacing.smd }}>
                      {accounts.slice(0, 5).map((a) => (
                        <Pressable
                          key={a.id}
                          accessibilityRole="button"
                          onPress={() => {
                            setAccount(a);
                            setAccounts([]);
                          }}
                          style={{ borderRadius: radius.lg, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}
                        >
                          <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                            {[a.first_name, a.last_name].filter(Boolean).join(" ")}
                          </Text>
                          <Text variant="caption" tone="textMuted">{membershipNo(a.tybid) || a.username || a.email || a.phone_number}</Text>
                        </Pressable>
                      ))}
                    </View>
                  ) : null}
                  {account ? (
                    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                      <View>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                          {[account.first_name, account.last_name].filter(Boolean).join(" ")}
                        </Text>
                        <Text variant="caption" tone="textMuted">{membershipNo(account.tybid) || account.username || account.email}</Text>
                      </View>
                      <Pressable accessibilityRole="button" onPress={() => setAccount(null)}>
                        <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Clear</Text>
                      </Pressable>
                    </View>
                  ) : null}
                </View>


            </View>

            <View style={{ gap: spacing.mdg }}>
              <Text style={{ fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>3. Players</Text>
              <View style={{ flexDirection: "row", gap: spacing.smd }}>
                {Array.from({ length: maxPlayers }, (_, i) => i + 1).map((n) => (
                  <Pressable
                    key={n}
                    accessibilityRole="button"
                    accessibilityState={{ selected: players === n }}
                    accessibilityLabel={`${n} ${n === 1 ? "player" : "players"}`}
                    onPress={() => setPlayers(n)}
                    style={{ flex: 1, height: 52, borderRadius: radius.lg, borderWidth: players === n ? 2 : 1, borderColor: players === n ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: players === n ? semantic.colors.brand : semantic.colors.surface, alignItems: "center", justifyContent: "center" }}
                  >
                    <Text style={{ fontSize: 20, fontWeight: "800", color: players === n ? semantic.colors.textInverse : semantic.colors.text }}>{n}</Text>
                  </Pressable>
                ))}
              </View>
            </View>

            <View style={{ gap: spacing.mdg }}>
              <Text style={{ fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>4. Payment</Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, backgroundColor: semantic.colors.brandSoft, padding: spacing.lgx }}>
                <Wallet size={18} strokeWidth={2.4} color={semantic.colors.brand} />
                <View style={{ flex: 1 }}>
                  <Text style={{ fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>
                    {total > 0 ? `${formatNaira(total)} from ${account ? `${account.first_name || "their"}'s` : "their"} TYB wallet` : "From their TYB wallet"}
                  </Text>
                  {priceLines && (players > 1 || quote?.seats[0]?.price_tier !== "member") ? <Text variant="caption" tone="textMuted">{priceLines}</Text> : null}
                  <Text variant="caption" tone="textMuted">
                    {"Not enough in the wallet? They top up in the app, then you try again."}
                  </Text>
                </View>
              </View>
              <Field label="Notes" value={notes} onChangeText={setNotes} placeholder="Optional note" />
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ checked: autoCheckIn }}
                onPress={() => setAutoCheckIn((v) => !v)}
                style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
              >
                <Text variant="body" style={{ fontWeight: "600", color: semantic.colors.text }}>Check in on arrival</Text>
                <View style={{ width: 44, height: 26, borderRadius: radius.full, padding: 3, backgroundColor: autoCheckIn ? semantic.colors.brand : semantic.colors.surfaceMuted }}>
                  <View style={{ width: 20, height: 20, borderRadius: radius.full, backgroundColor: semantic.colors.surface, transform: [{ translateX: autoCheckIn ? 18 : 0 }] }} />
                </View>
              </Pressable>
            </View>

            {error ? <Text variant="caption" tone="danger">{error}</Text> : null}
          </View>
        </>
      )}
    </RoleScreen>
  );
}
