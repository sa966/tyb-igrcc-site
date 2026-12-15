import React, { useEffect, useMemo, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { CalendarCheck, Check, ChevronLeft, Flag, Minus, Play, Plus, Tag, Trophy, Users } from "lucide-react-native";
import { Avatar, BottomAction, Button, dialog, Field, HandicapBadge, IconButton, Pressable, Screen, Text } from "@tyb/ui-native";
import { isStaging } from "@tyb/config";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Booking, HandicapGrade, ScoreEntryMode } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { setActiveRound, sliceHolesFor, type LiveRound, type RoundHoleMeta, type RoundScoreRow } from "../../features/round/store";
import { getPendingBooking } from "../../features/booking/store";
import { bookingTeeLabel, fetchPlayableBookings } from "../../features/booking/playable";
import { FlightRoster } from "../../features/booking/flight-roster";
import { clubTodayISO, isClubToday, parseClubDateTime } from "../../lib/club-time";
import { dateLabel } from "../../features/player/home-data";
import { describeError } from "../../lib/errors";
import { openRoundInLiveScoring, watchSyncActiveRound } from "../../lib/watch-relay";
import { gradeFor } from "../../lib/grade-for";
import { playingHandicap, useRemoteConfig } from "../../lib/remote-config";

type Step = 0 | 1;

/** `tournament` hands off to the tournaments hub — a player joins an existing
 *  event through registration, not by starting a round from here. Creating and
 *  administering events stays with staff in the management console. */
const gameTypes = [
  { id: "normal", label: "Normal round", detail: "Casual or handicap-qualifying", Icon: Flag, disabled: false },
  { id: "tournament", label: "Tournament", detail: "Join an event and follow standings", Icon: Trophy, disabled: false },
];

/** Every casual round is individual for now — pairs/team groupings and
 *  match play aren't built yet, so they aren't offered. Stableford is scored
 *  and ranked on points by the backend (round_settings.scoring_format). */
const scoring = [
  { id: "stroke", label: "Stroke play", detail: "Lowest total strokes wins" },
  { id: "stableford", label: "Stableford", detail: "Points per hole vs par, after handicap — most points wins" },
] as const;
type ScoringFormat = (typeof scoring)[number]["id"];

/** Who's allowed to record a given player's score. "scattered" is enforced
 *  server-side (round/service.py) by rejecting a self-entered score and
 *  requiring another participant to submit it instead — a light anti-
 *  sandbagging measure for competitive rounds. */
const scoreEntryModes: { id: ScoreEntryMode; label: string; detail: string }[] = [
  { id: "anyone", label: "Anyone records", detail: "Any player can enter any score" },
  { id: "scattered", label: "Scattered", detail: "Players record for each other, not themselves" },
];

interface PartyMember {
  account_id: string;
  name: string;
  avatar?: string;
  grade: HandicapGrade;
  index: number;
  isSelf?: boolean;
}

const TEE_BOXES = ["White", "Yellow", "Blue", "Red"];

const HOLE_TYPES = [
  { id: "full_18", label: "Full 18" },
  { id: "front_9", label: "Front 9" },
  { id: "back_9", label: "Back 9" },
];

interface MemberSettings {
  teeBox?: string;
  /** Set only when the golfer changes it; otherwise the server works it out. */
  playingHcp?: number;
}

function MiniStepper({
  value,
  min,
  max,
  step = 1,
  suffix = "",
  onChange,
  accessibilityLabel,
}: {
  value: number;
  min: number;
  max: number;
  step?: number;
  suffix?: string;
  onChange: (v: number) => void;
  accessibilityLabel?: string;
}) {
  const clamp = (v: number) => Math.min(max, Math.max(min, v));
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel ? `${accessibilityLabel}, decrease` : "Decrease"}
        hitSlop={8}
        onPress={() => onChange(clamp(value - step))}
        style={{ width: 26, height: 26, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}
      >
        <Minus size={12} strokeWidth={3} color={semantic.colors.textMuted} />
      </Pressable>
      <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: semantic.colors.text, minWidth: 44, textAlign: "center" }}>
        {value}{suffix}
      </Text>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel ? `${accessibilityLabel}, increase` : "Increase"}
        hitSlop={8}
        onPress={() => onChange(clamp(value + step))}
        style={{ width: 26, height: 26, borderRadius: radius.full, backgroundColor: semantic.colors.brand, alignItems: "center", justifyContent: "center" }}
      >
        <Plus size={12} strokeWidth={3} color={semantic.colors.textInverse} />
      </Pressable>
    </View>
  );
}

export default function PlaySetupScreen() {
  const { profile } = useAuth();
  const [step, setStep] = useState<Step>(0);
  const [gameType, setGameType] = useState("normal");
  const [scoreMode, setScoreMode] = useState<ScoringFormat>("stroke");
  const [scoreEntryMode, setScoreEntryMode] = useState<ScoreEntryMode>("anyone");
  const [roundName, setRoundName] = useState("");
  const groupLabel = `Individual · ${scoreMode === "stableford" ? "Stableford" : "Stroke play"}`;

  const [holeType, setHoleType] = useState("full_18");
  const [startHole, setStartHole] = useState(1);
  const [hcpAllowance, setHcpAllowance] = useState(95);

  const [overrides, setOverrides] = useState<Record<string, MemberSettings>>({});

  // Every round is played on a confirmed tee-time booking: it sets the
  // round's date/tee time and exactly who plays — the players chosen at
  // checkout. Straight from checkout that's the booking just paid for;
  // otherwise the golfer picks one of their bookings for today.
  const [bookings, setBookings] = useState<Booking[] | null>(null);
  const [bookingId, setBookingId] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    fetchPlayableBookings()
      .catch(() => [] as Booking[])
      .then((list) => {
        if (cancelled) return;
        setBookings(list);
        const pending = getPendingBooking();
        const pendingId = pending?.payment?.booking_id ?? pending?.booking?.id;
        // A round can only be started on the booking's tee date (club
        // time); later bookings are listed but can't be picked yet.
        const preferred =
          list.find((b) => b.id === pendingId && isClubToday(b.tee_date) && !b.has_round) ??
          list.find((b) => isClubToday(b.tee_date) && !b.has_round);
        setBookingId((current) => current ?? preferred?.id ?? null);
      });
    return () => { cancelled = true; };
  }, []);
  // A round can start on a booking today, until 2 hours after its tee time, once.
  const whyNotPlayable = (b: Booking): string | null => {
    if (b.open_round_id) return "Your group's round has started · Tap to join";
    if (b.has_round) return "Round already played";
    if (!isClubToday(b.tee_date)) return `Available on ${bookingTeeLabel({ tee_date: b.tee_date, tee_time: undefined })}`;
    const at = parseClubDateTime(b.tee_date, b.tee_time);
    if (at && Date.now() > at.getTime() + 2 * 3_600_000) return "Tee time has passed";
    return null;
  };
  const selectedBooking = bookings?.find((b) => b.id === bookingId && !whyNotPlayable(b)) ?? null;
  const hasOnlyLaterBookings = Boolean(bookings && bookings.length > 0 && !bookings.some((b) => isClubToday(b.tee_date)));
  const noBookingTitle = hasOnlyLaterBookings ? "Your tee time isn't today" : "Book a tee time first";
  const noBookingMessage = hasOnlyLaterBookings
    ? "A round can only be started on the day of its tee-time booking."
    : "You need a confirmed tee-time booking to start a round.";

  // The party is the booking's players: members are on the scorecard;
  // guests (no club account) keep their seats on the booking only.
  const [party, setParty] = useState<PartyMember[]>([]);
  const [guestNames, setGuestNames] = useState<string[]>([]);
  const [partyFor, setPartyFor] = useState<string | null>(null);
  const [partyError, setPartyError] = useState(false);
  const selectedId = selectedBooking?.id ?? null;
  // Loading until the players of the currently selected booking are in.
  const partyLoading = selectedId != null && partyFor !== selectedId;
  // Staging only: let a golfer start a round without a tee-time booking.
  const allowNoBooking = isStaging();
  const [noBooking, setNoBooking] = useState(false);
  const self: PartyMember | null = useMemo(
    () =>
      profile
        ? {
            account_id: profile.id,
            name: [profile.first_name, profile.last_name].filter(Boolean).join(" ") || "You",
            avatar: profile.avatar_url,
            grade: gradeFor(profile.handicap ?? 12),
            index: profile.handicap ?? 12,
            isSelf: true,
          }
        : null,
    [profile],
  );
  useEffect(() => {
    if (!self || !selectedId) return;
    let cancelled = false;
    client()
      .getBookingPlayers(selectedId, true)
      .then(async (players) => {
        const sorted = [...players].sort((x, y) => x.position - y.position);
        const others = sorted.filter((p) => p.account_id && p.account_id !== self.account_id);
        const accounts = await Promise.all(others.map((p) => client().getAccount(p.account_id as string).catch(() => null)));
        if (cancelled) return;
        const members: PartyMember[] = others.map((p, i) => {
          const a = accounts[i];
          const index = a?.handicap ?? 12;
          return {
            account_id: p.account_id as string,
            name: [p.first_name ?? a?.first_name, p.last_name ?? a?.last_name].filter(Boolean).join(" ") || a?.username || "Member",
            avatar: p.profile_image_url ?? a?.avatar_url,
            grade: gradeFor(index),
            index,
          };
        });
        setParty([self, ...members]);
        setGuestNames(sorted.filter((p) => !p.account_id).map((p) => p.guest_name || "Guest"));
        setPartyError(false);
        setPartyFor(selectedId);
      })
      .catch(() => {
        if (cancelled) return;
        // Couldn't read the booking's players: play on your own rather than guess.
        setParty([self]);
        setGuestNames([]);
        setPartyError(true);
        setPartyFor(selectedId);
      });
    return () => { cancelled = true; };
  }, [self, selectedId]);
  // A round started without a booking (staging) is just you.
  useEffect(() => {
    if (noBooking && !selectedId && self) {
      setParty([self]);
      setGuestNames([]);
      setPartyError(false);
    }
  }, [noBooking, selectedId, self]);

  // Scattered scoring needs someone else to record your card.
  const entryMode: ScoreEntryMode = party.length < 2 ? "anyone" : scoreEntryMode;

  const course = useRemoteConfig().course;
  const nine = holeType !== "full_18";
  const autoHcp = (m: PartyMember) => playingHandicap(m.index, course, hcpAllowance, nine);
  const [busy, setBusy] = useState(false);

  async function joinFlightRound(roundId: string) {
    try {
      await client().joinRound(roundId);
      await openRoundInLiveScoring(roundId);
    } catch (e) {
      dialog.alert("Couldn't join round", describeError(e));
    }
  }

  async function startRound() {
    if (gameType === "tournament") {
      router.replace("/player/tournaments");
      return;
    }
    if (!selectedBooking && !(allowNoBooking && noBooking)) {
      dialog.alert(noBookingTitle, noBookingMessage);
      return;
    }
    if (partyLoading || party.length === 0) {
      dialog.alert("Just a moment", "Still loading the players.");
      return;
    }
    setBusy(true);
    try {
      const created = await client().createRound({
        name: roundName.trim() || `${groupLabel} · ${dateLabel(selectedBooking?.tee_date ?? clubTodayISO())}`,
        hole_type: holeType,
        starting_hole: startHole,
        ...(selectedBooking ? { tee_time_booking_id: selectedBooking.id } : {}),
        participants: party.map((m) => ({ account_id: m.account_id })),
        round_settings: {
          handicap_allowance: hcpAllowance,
          // Handicap stroke play: rank on net (gross minus strokes received)
          // at any allowance, not only below 100%.
          net_scoring: true,
          score_entry_mode: entryMode,
          scoring_format: scoreMode,
        },
      });

      // Someone in the flight had already started this tee time's round:
      // the server added this golfer to it, so open that round instead.
      if ((created as { joined_existing?: boolean }).joined_existing) {
        await openRoundInLiveScoring(created.id);
        return;
      }

      // createRound()'s round_settings only keeps a fixed allowlist —
      // tee_boxes/playing_handicaps aren't in it and were previously
      // silently dropped. A follow-up update() genuinely merges arbitrary
      // keys, so that's how these actually persist.
      await client()
        .updateRound(created.id, {
          tee_boxes: Object.fromEntries(
            party.map((m) => [m.account_id, overrides[m.account_id]?.teeBox ?? "White"]),
          ),
          // Only handicaps the golfer changed; the rest come from the club's
          // course rating / slope on the server.
          playing_handicaps: Object.fromEntries(
            party
              .filter((m) => overrides[m.account_id]?.playingHcp != null)
              .map((m) => [m.account_id, overrides[m.account_id]?.playingHcp as number]),
          ),
        })
        .catch(() => {});

      let holes: RoundHoleMeta[] = [];
      try {
        const scorecard = await client().getRoundScorecard(created.id);
        holes = sliceHolesFor(
          (scorecard.holes ?? []).map((h) => ({
            par: h.par ?? null,
            yards: h.metres_gents != null ? Math.round(h.metres_gents * 1.0936133) : null,
          })),
          holeType,
        ) ?? [];
      } catch {
        // Scorecard unavailable — hole par/yards simply stay empty.
      }

      const round: LiveRound = {
        id: created.id,
        name: created.name ?? groupLabel,
        format: groupLabel,
        hole: 1,
        par: holes[0]?.par ?? null,
        yards: holes[0]?.yards ?? null,
        holes,
        startedAt: new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }),
        scoreEntryMode: entryMode,
        scoringFormat: scoreMode,
        players: party.map<RoundScoreRow>((m) => ({
          golferId: m.account_id,
          name: m.name,
          grade: m.grade,
          avatar: m.avatar,
          index: m.index,
          holes: Array(holes.length || 18).fill(null),
        })),
      };
      setActiveRound(round);
      watchSyncActiveRound();
      router.replace("/player/live-scoring");
    } catch (e) {
      dialog.alert("Couldn't start round", describeError(e));
    } finally {
      setBusy(false);
    }
  }

  const stepTitles = ["How are you playing?", "Handicaps & tees"];
  const isTournament = gameType === "tournament";
  const footerLabel = isTournament && step === 0
    ? "Open tournaments"
    : step === 0
      ? "Next · Handicaps & tees"
      : "Start round";

  return (
    <Screen
      footer={
        <BottomAction hint={step === 1 ? "Scores entered offline will sync when you're back in range." : undefined}>
          <Button
            label={footerLabel}
            icon={step === 1 ? Play : undefined}
            loading={busy}
            disabled={!isTournament && step === 0 && Boolean(selectedBooking) && partyLoading}
            onPress={() => {
              if (step === 1 || (isTournament && step === 0)) {
                void startRound();
                return;
              }
              if (step === 0 && !selectedBooking && !(allowNoBooking && noBooking)) {
                dialog.alert(noBookingTitle, noBookingMessage);
                return;
              }
              setStep(1);
            }}
          />
        </BottomAction>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <IconButton
            icon={ChevronLeft}
            label="Back"
            onPress={() => {
              if (step !== 0) { setStep((s) => Math.max(0, s - 1) as Step); return; }
              if (router.canGoBack()) router.back();
              else router.replace("/player");
            }}
            background={semantic.colors.surface}
            style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }}
          />
          <Text variant="label" style={{ color: semantic.colors.text }}>New game</Text>
          <View style={{ width: 36 }} />
        </View>

        <View style={{ flexDirection: "row", gap: spacing.smd, marginTop: spacing.lgx }}>
          {[0, 1].map((i) => (
            <View key={i} style={{ flex: 1, height: 6, borderRadius: radius.full, backgroundColor: i <= step ? semantic.colors.brand : semantic.colors.borderLight }} />
          ))}
        </View>

        <Text variant="display" style={{ fontSize: 22, marginTop: spacing.xl5, color: semantic.colors.text }}>
          {stepTitles[step]}
        </Text>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.lgx }}>
        {step === 0 ? (
          <>
            <View style={{ gap: spacing.mdg }}>
              {gameTypes.map((g) => {
                const active = gameType === g.id;
                return (
                  <Pressable
                    key={g.id}
                    accessibilityRole="button"
                    accessibilityState={{ selected: active, disabled: g.disabled }}
                    disabled={g.disabled}
                    onPress={() => setGameType(g.id)}
                    style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: 24, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, opacity: g.disabled ? 0.45 : 1 }}
                  >
                    <View style={{ width: 40, height: 40, borderRadius: 16, backgroundColor: active ? semantic.colors.brandSoft : semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                      <g.Icon size={20} strokeWidth={2.4} color={active ? semantic.colors.brand : semantic.colors.textMuted} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{g.label}</Text>
                      <Text variant="caption" tone="textMuted">{g.detail}</Text>
                    </View>
                    {active ? (
                      <View style={{ width: 24, height: 24, borderRadius: radius.full, backgroundColor: semantic.colors.brand, alignItems: "center", justifyContent: "center" }}>
                        <Check size={14} strokeWidth={3.5} color={semantic.colors.textInverse} />
                      </View>
                    ) : null}
                  </Pressable>
                );
              })}
            </View>

            {isTournament ? null : (
              <View>
                <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Tee time</Text>
                {bookings === null ? (
                  <Text variant="caption" tone="textMuted">Loading your bookings…</Text>
                ) : bookings.length === 0 ? (
                  <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>No confirmed tee time</Text>
                    <Text variant="caption" tone="textMuted">
                      Book a tee time to start a round.
                    </Text>
                    <Button label="Book a tee time" icon={CalendarCheck} onPress={() => router.push("/player/book")} />
                  </View>
                ) : (
                  <View style={{ gap: spacing.smd }}>
                    {bookings.map((b) => {
                      const blocked = whyNotPlayable(b);
                      const playableToday = !blocked;
                      const joinable = Boolean(b.open_round_id) && isClubToday(b.tee_date);
                      const active = playableToday && b.id === bookingId;
                      const dimmed = !playableToday && !joinable;
                      return (
                        <Pressable
                          key={b.id}
                          accessibilityRole="button"
                          accessibilityLabel={joinable ? "Join round" : undefined}
                          accessibilityState={{ selected: active, disabled: !playableToday && !joinable }}
                          disabled={!playableToday && !joinable}
                          onPress={() => (joinable ? void joinFlightRound(b.open_round_id as string) : (setNoBooking(false), setBookingId(b.id)))}
                          style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, opacity: dimmed ? 0.45 : 1 }}
                        >
                          <View style={{ flex: 1 }}>
                            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{bookingTeeLabel(b)}</Text>
                            <Text variant="caption" tone="textMuted">
                              {playableToday
                                ? `${b.players_count} player${b.players_count === 1 ? "" : "s"} · Ref ${b.booking_reference}`
                                : blocked}
                            </Text>
                          </View>
                          <View style={{ width: 18, height: 18, borderRadius: radius.full, borderWidth: active ? 5 : 2, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
                        </Pressable>
                      );
                    })}
                  </View>
                )}
                {allowNoBooking ? (
                  <Pressable
                    accessibilityRole="button"
                    accessibilityState={{ selected: noBooking }}
                    onPress={() => { setBookingId(null); setNoBooking((v) => !v); }}
                    style={{ marginTop: spacing.smd, flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: noBooking ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
                  >
                    <View style={{ flex: 1 }}>
                      <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Start without a tee time</Text>
                      <Text variant="caption" tone="textMuted">Staging only — play a round that isn&apos;t tied to a booking.</Text>
                    </View>
                    <View style={{ width: 18, height: 18, borderRadius: radius.full, borderWidth: noBooking ? 5 : 2, borderColor: noBooking ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
                  </Pressable>
                ) : null}
              </View>
            )}

            {!isTournament && (selectedBooking || (allowNoBooking && noBooking)) ? (
              <View>
                <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Players</Text>
                <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
                  {partyLoading ? (
                    <Text variant="caption" tone="textMuted">Loading the players on this booking…</Text>
                  ) : (
                    <>
                      {party.map((m) => (
                        <View key={m.account_id} style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                          <Avatar name={m.name} source={m.avatar} size={32} />
                          <Text variant="body" style={{ flex: 1, fontWeight: "700", color: semantic.colors.text }} numberOfLines={1}>
                            {m.isSelf ? `${m.name} (you)` : m.name}
                          </Text>
                        </View>
                      ))}
                      {guestNames.map((g, i) => (
                        <View key={`g-${i}`} style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                          <View style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                            <Users size={14} strokeWidth={2.4} color={semantic.colors.textMuted} />
                          </View>
                          <Text variant="body" tone="textMuted" style={{ flex: 1 }} numberOfLines={1}>{g} · guest, not on the scorecard</Text>
                        </View>
                      ))}
                      <Text variant="caption" tone="textMuted">
                        {partyError
                          ? "Couldn't load the other players on this booking, so this round is just you."
                          : "Players come from your booking. To change them, change the booking."}
                      </Text>
                    </>
                  )}
                </View>
                <View style={{ marginTop: spacing.xl3 }}>
                  <FlightRoster teeTimeId={selectedBooking?.tee_time_id} selfAccountId={profile?.id} />
                </View>
              </View>
            ) : null}

            <View>
              <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Scoring</Text>
              <View style={{ gap: spacing.smd }}>
                {scoring.map((s) => {
                  const active = scoreMode === s.id;
                  return (
                    <Pressable key={s.id} accessibilityRole="button" onPress={() => setScoreMode(s.id)} style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{s.label}</Text>
                        <Text variant="caption" tone="textMuted">{s.detail}</Text>
                      </View>
                      <View style={{ width: 18, height: 18, borderRadius: radius.full, borderWidth: active ? 5 : 2, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View>
              <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Score entry</Text>
              <View style={{ gap: spacing.smd }}>
                {scoreEntryModes.map((m) => {
                  const active = entryMode === m.id;
                  const off = m.id === "scattered" && party.length < 2;
                  return (
                    <Pressable key={m.id} accessibilityRole="button" accessibilityState={{ selected: active, disabled: off }} disabled={off} onPress={() => setScoreEntryMode(m.id)} style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, opacity: off ? 0.45 : 1 }}>
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{m.label}</Text>
                        <Text variant="caption" tone="textMuted">{off ? "Needs at least two players on the booking" : m.detail}</Text>
                      </View>
                      <View style={{ width: 18, height: 18, borderRadius: radius.full, borderWidth: active ? 5 : 2, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
                    </Pressable>
                  );
                })}
              </View>
            </View>
          </>
        ) : (
          <>
            <Field
              icon={Tag}
              label="Round name"
              placeholder={`${groupLabel} · ${dateLabel(selectedBooking?.tee_date ?? clubTodayISO())}`}
              value={roundName}
              onChangeText={setRoundName}
              maxLength={60}
            />

            <View style={{ gap: spacing.lgx }}>
              {party.map((m) => {
                const set = overrides[m.account_id];
                const playingHcp = set?.playingHcp ?? autoHcp(m);
                const teeBox = set?.teeBox ?? "White";
                return (
                  <View key={m.account_id} style={{ borderRadius: 24, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                      <Avatar name={m.name} source={m.avatar} size={36} />
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                          {m.name} {m.isSelf ? <Text variant="body" tone="textMuted">(you)</Text> : null}
                        </Text>
                        <Text variant="caption" tone="textMuted">
                          Index {m.index < 0 ? `+${Math.abs(m.index).toFixed(1)}` : m.index.toFixed(1)}
                          {set?.playingHcp == null ? " · playing handicap from the course" : " · changed by you"}
                        </Text>
                      </View>
                      <HandicapBadge grade={m.grade} index={m.index} />
                    </View>
                    <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.lgx }}>
                      <View style={{ flex: 1, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, paddingVertical: spacing.mdg, paddingHorizontal: spacing.smd, alignItems: "center" }}>
                        <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 0.6 }}>Playing HCP</Text>
                        <View style={{ marginTop: 4 }}>
                          <MiniStepper
                            accessibilityLabel={`${m.name} playing handicap`}
                            value={playingHcp}
                            min={-10}
                            max={54}
                            onChange={(v) => setOverrides((prev) => ({ ...prev, [m.account_id]: { ...prev[m.account_id], playingHcp: v } }))}
                          />
                        </View>
                      </View>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`${m.name} tee box, ${teeBox}`}
                        onPress={() => {
                          const next = TEE_BOXES[(TEE_BOXES.indexOf(teeBox) + 1) % TEE_BOXES.length];
                          setOverrides((prev) => ({ ...prev, [m.account_id]: { ...prev[m.account_id], teeBox: next } }));
                        }}
                        style={{ flex: 1, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, paddingVertical: spacing.mdg, paddingHorizontal: spacing.smd, alignItems: "center" }}
                      >
                        <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 0.6 }}>Tee box</Text>
                        <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: semantic.colors.text, marginTop: 4 }}>{teeBox}</Text>
                        <Text variant="meta" tone="textMuted" style={{ marginTop: 1 }}>Tap to change</Text>
                      </Pressable>
                    </View>
                  </View>
                );
              })}
            </View>

            <View>
              <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Game settings</Text>
              <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
                <View style={{ padding: spacing.lgx }}>
                  <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 0.8, fontWeight: "700" }}>Holes</Text>
                  <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.mdg }}>
                    {HOLE_TYPES.map((h) => {
                      const active = holeType === h.id;
                      return (
                        <Pressable
                          key={h.id}
                          accessibilityRole="button"
                          onPress={() => {
                            setHoleType(h.id);
                            setStartHole(1);
                          }}
                          style={{ flex: 1, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : semantic.colors.surface, paddingVertical: spacing.mdg, alignItems: "center" }}
                        >
                          <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>{h.label}</Text>
                        </Pressable>
                      );
                    })}
                  </View>
                </View>
                <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lgx, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
                  <View>
                    <Text variant="body" style={{ fontWeight: "600", color: semantic.colors.text }}>Start hole</Text>
                    <Text variant="meta" tone="textMuted">Where the round begins</Text>
                  </View>
                  <MiniStepper accessibilityLabel="Start hole" value={startHole} min={1} max={holeType === "full_18" ? 18 : 9} onChange={setStartHole} />
                </View>
                <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: spacing.lgx, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
                  <View>
                    <Text variant="body" style={{ fontWeight: "600", color: semantic.colors.text }}>Handicap allowance</Text>
                    <Text variant="meta" tone="textMuted">Applies to all players</Text>
                  </View>
                  <MiniStepper accessibilityLabel="Handicap allowance" value={hcpAllowance} min={70} max={100} step={5} suffix="%" onChange={setHcpAllowance} />
                </View>
              </View>
            </View>
          </>
        )}
      </View>
    </Screen>
  );
}
