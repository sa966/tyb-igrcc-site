import React, { useCallback, useEffect, useState } from "react";
import { KeyboardAvoidingView, Modal, View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { Bell, CalendarPlus, ChevronDown, ChevronRight, Clock, CloudOff, Flag, History, MapPin, Plus, Radio, TrendingUp, Trophy, Wallet, X } from "lucide-react-native";
import { Avatar, Button, Card, Chip, HandicapBadge, Pressable, SyncBanner, Text, dialog } from "@tyb/ui-native";
import { palette, radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { Booking, RoundInvitation, Tournament } from "@tyb/schema";
import { useConnectivity } from "../../lib/use-connectivity";
import { allowedWorkspaces, useAuth } from "../../lib/auth-context";
import { useFeatures, type FeatureKey } from "../../lib/feature-flags";
import { client } from "../../lib/client";
import { gradeFor } from "../../lib/grade-for";
import { parseClubDateTime } from "../../lib/club-time";
import { serverErrorMessage } from "../../lib/errors";
import { ErrorState } from "../../components/load-state";
import { TOPUP_AMOUNTS, useWalletTopup } from "../../lib/use-wallet-topup";
import { useHomeData, dateLabel } from "../../features/player/home-data";
import { RoleScreen } from "../../components/role-screen";
import { getActiveRound, getPersistedActiveRoundId, setActiveRound } from "../../features/round/store";
import { buildLiveRoundFromBackend, openRoundInLiveScoring } from "../../lib/watch-relay";
import { useCachedResource } from "../../lib/resource-cache";
import { useAutoRefresh } from "../../lib/use-auto-refresh";
import { LivescoreSheet } from "../../features/tournament/livescore-sheet";
import { useLiveTournaments } from "../../features/tournament/use-live-tournaments";
import { OngoingEventTicker } from "../../features/tournament/ongoing-event-ticker";
import { useMyTournaments } from "../../features/tournament/use-my-tournaments";
import { MyTournamentsSection } from "../../features/tournament/my-tournament-card";
import { useJoinableTournaments } from "../../features/tournament/use-joinable-tournaments";
import { JoinableTournamentsSection } from "../../features/tournament/joinable-tournament-card";
import { ClubNewsSection } from "../../features/news/club-news-section";
import { SubscriptionBanner } from "../../features/membership/SubscriptionBanner";
import { UrgentNewsBanner } from "../../features/news/urgent-banner";
import { ProfileCompletionPrompt } from "../../features/profile-completion/ProfileCompletionPrompt";
import { OtherTopupAmount } from "../../features/wallet/OtherTopupAmount";

type ActiveBooking = Booking & { booking_id?: string };

function timeShort(time?: string): string {
  if (!time) return "—";
  const [h, m] = time.split(":");
  return h && m ? `${h}:${m}` : time;
}

const quickActions: { id: string; label: string; icon: typeof Wallet; route: "/player/book" | "/player/bookings" | "/player/stats" | "/player/transactions"; feature: FeatureKey }[] = [
  { id: "book", label: "Book", icon: CalendarPlus, route: "/player/book", feature: "tee_time_booking" },
  { id: "history", label: "History", icon: History, route: "/player/bookings", feature: "booking_history" },
  { id: "stats", label: "Stats", icon: TrendingUp, route: "/player/stats", feature: "stats" },
  { id: "wallet", label: "Transactions", icon: Wallet, route: "/player/transactions", feature: "transactions" },
];

export default function PlayerHomeScreen() {
  const connectivity = useConnectivity();
  const offline = !connectivity.isConnected;
  // Restored offline on cold start (cached profile, not yet re-validated).
  const { profileStale } = useAuth();
  const { profile, hero, bookings, rounds, refresh: refreshHome } = useHomeData();
  const on = useFeatures();
  // One role (most players): the avatar opens Settings, no role switcher.
  const singleRole = allowedWorkspaces(profile?.account_type, profile?.is_tournament_scorer).length <= 1;
  const [invites, setInvites] = useState<RoundInvitation[]>([]);
  const [invitesBusy, setInvitesBusy] = useState<string | null>(null);
  const [invitesError, setInvitesError] = useState(false);
  const [unread, setUnread] = useState(0);
  const [walletBalance, setWalletBalance] = useCachedResource<number | null>("wallet:balance", null);
  const [showTopup, setShowTopup] = useState(false);
  // Livescore sheet is mounted on demand — its socket only opens while shown.
  const [livescoreTournament, setLivescoreTournament] = useState<Tournament | null>(null);
  const liveTournaments = useLiveTournaments();
  const myTournaments = useMyTournaments();
  const joinable = useJoinableTournaments();
  const refreshWallet = useCallback(() => {
    return client()
      .getWallet()
      .then((w) => setWalletBalance(w.balance))
      .catch(() => {});
  }, [setWalletBalance]);
  const { topupAmount, setTopupAmount, topupBusy, topupError, confirmTopup, reset } = useWalletTopup(() => {
    refreshWallet();
    setShowTopup(false);
  });

  const loadInvites = useCallback(() => {
    return client()
      .getInvitations()
      .then((list) => {
        setInvites(list.filter((i) => i.status === "invited"));
        setInvitesError(false);
      })
      // Keep whatever invites were already showing; flag the failure so the
      // section can offer a retry instead of silently looking empty.
      .catch(() => setInvitesError(true));
  }, []);

  const [resumableRoundName, setResumableRoundName] = useState<string | null>(null);
  useEffect(() => {
    if (getActiveRound()) return; // already live in this session, nothing to detect
    getPersistedActiveRoundId().then(async (id) => {
      if (!id) return;
      try {
        const round = await client().getRound(id);
        if (round.is_complete) return; // stale — already finished elsewhere
        const live = await buildLiveRoundFromBackend(id);
        if (!live) return;
        setActiveRound(live);
        setResumableRoundName(live.name);
      } catch {
        // backend round lookup failed — leave it, the id stays persisted
        // and this check just retries next time the home screen mounts
      }
    });
  }, []);

  // A pushed screen (notifications, booking detail, payment) changes the unread
  // count, invites and wallet balance, so these reload on every refresh.
  const loadExtras = useCallback(
    () =>
      Promise.all([
        client()
          .unreadCount()
          .then(setUnread)
          .catch(() => {}),
        loadInvites(),
        refreshWallet(),
      ]),
    [loadInvites, refreshWallet],
  );
  useEffect(() => {
    void loadExtras();
  }, [loadExtras]);
  const { reload: reloadLive } = liveTournaments;
  // My/joinable tournaments already re-read on every focus themselves.
  const load = useCallback(() => {
    reloadLive();
    return Promise.all([refreshHome(), loadExtras()]);
  }, [reloadLive, refreshHome, loadExtras]);
  useAutoRefresh(load);
  const pullToRefresh = () => {
    myTournaments.reload();
    joinable.reload();
    return load();
  };

  async function respondToInvite(roundId: string, accept: boolean) {
    setInvitesBusy(roundId);
    let responded = false;
    try {
      await (accept ? client().acceptInvitation(roundId) : client().declineInvitation(roundId));
      responded = true;
      setInvites((prev) => prev.filter((i) => i.round_id !== roundId));
      if (accept) {
        // Accepting an invite means playing — load the round into the
        // scoring screen straight away instead of sitting on the dashboard.
        await openRoundInLiveScoring(roundId);
      }
    } catch (e) {
      if (responded) {
        // Accepted fine, only opening the scorecard failed — the round is
        // now under Rounds, so point the golfer there.
        dialog.alert(
          "Invite accepted",
          "We couldn't open the scorecard just now. You'll find the round under your rounds.",
          undefined,
          { tone: "warning" },
        );
      } else {
        // Leave the invite in place so the user can retry.
        dialog.alert(
          accept ? "Couldn't accept invite" : "Couldn't decline invite",
          serverErrorMessage(e) ?? "Check your connection and try again.",
          undefined,
          { tone: "danger" },
        );
      }
    } finally {
      setInvitesBusy(null);
    }
  }

  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  // Bookings that actually hold a tee time — a "pending" booking is just a
  // checkout attempt that hasn't been paid yet (or never will be), so it
  // shouldn't occupy the countdown hero or the upcoming list as if it were
  // real. Only surface ones payment has actually gone through for.
  const isPaidBooking = (b: Booking) =>
    b.booking_status === "success" || b.booking_status === "paid" || b.booking_status === "confirmed";

  // Every paid, non-cancelled booking still to come, soonest
  // first. `hero` (getActiveBooking) already gives us the closest one; this
  // list is what lets the card surface the rest of them.
  const upcomingBookings: ActiveBooking[] = [...bookings]
    .filter((b): b is ActiveBooking => {
      if (!isPaidBooking(b)) return false;
      if (!b.tee_date || !b.tee_time) return false;
      // Tee dates/times are club-local (Lagos), not the phone's zone.
      const t = parseClubDateTime(b.tee_date, b.tee_time)?.getTime();
      // Only tee times still to come; once it has gone off it's in History
      // (and its round under Recent rounds).
      return t != null && Number.isFinite(t) && t > now && !b.has_round;
    })
    .sort(
      (a, b) =>
        (parseClubDateTime(a.tee_date, a.tee_time)?.getTime() ?? 0) -
        (parseClubDateTime(b.tee_date, b.tee_time)?.getTime() ?? 0),
    );

  const closestBooking: ActiveBooking | null =
    upcomingBookings[0] ??
    (hero && typeof hero === "object" && hero.booking_status && hero.booking_status !== "cancelled" ? (hero as ActiveBooking) : null);

  // Tapping a peeked card previews it in the hero slot; it snaps back to the
  // closest upcoming tee time on its own after a few seconds so the card
  // never gets "stuck" showing something other than what's actually next.
  const [selectedBookingId, setSelectedBookingId] = useState<string | null>(null);
  useEffect(() => {
    if (!selectedBookingId) return;
    const t = setTimeout(() => setSelectedBookingId(null), 4000);
    return () => clearTimeout(t);
  }, [selectedBookingId]);

  const activeHero: ActiveBooking | null =
    (selectedBookingId ? upcomingBookings.find((b) => b.id === selectedBookingId) : null) ?? closestBooking;
  const peekedBookings = upcomingBookings.filter((b) => b.id !== activeHero?.id).slice(0, 2);

  const target = activeHero?.tee_date && activeHero?.tee_time ? parseClubDateTime(activeHero.tee_date, activeHero.tee_time)?.getTime() ?? 0 : 0;
  const diff = target > 0 ? Math.max(0, target - now) : 0;
  const cd = {
    hours: Math.floor(diff / 3_600_000),
    minutes: Math.floor(diff / 60_000) % 60,
    seconds: Math.floor(diff / 1_000) % 60,
  };

  const name = profile ? [profile.first_name, profile.last_name].filter(Boolean).join(" ") || "Golfer" : "Golfer";
  const roundsCount = profile?.stats?.total_rounds ?? profile?.total_rounds;
  const handicap = profile?.handicap != null ? profile.handicap : null;
  const membershipNo = profile?.membership_number;

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  // Only future, paid tee times (club time), soonest first.
  const upcoming = upcomingBookings.slice(0, 3);

  return (
    <RoleScreen
      workspace="player"
      activeTab="home"
      background="brand"
      statusBar="light"
      onRefresh={pullToRefresh}
      banner={<SyncBanner state={offline || profileStale ? "offline" : "online"} queued={connectivity.queued} onBrand />}
    >
      <View style={{ backgroundColor: semantic.colors.brand, paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl5 + spacing.xxl }}>
        <UrgentNewsBanner />
        {on("tournament_scoreboard") ? <OngoingEventTicker event={liveTournaments.live[0]} /> : null}
        <View style={{ flexDirection: "row", alignItems: "flex-start", justifyContent: "space-between" }}>
          <View>
            <Text variant="meta" tone="textInverseMuted">{greeting}</Text>
            <Text variant="display" style={{ color: semantic.colors.textInverse, fontSize: 24, marginTop: 2 }}>
              {name}
            </Text>
          </View>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            {on("notifications") ? (
            <Pressable
              accessibilityRole="button" accessibilityLabel="Notifications"
              onPress={() => router.push("/player/notifications")}
              style={{ width: 36, height: 36, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.1)", alignItems: "center", justifyContent: "center" }}
            >
              <Bell size={17} strokeWidth={2.3} color={semantic.colors.textInverse} />
              {unread > 0 ? (
                <View style={{ position: "absolute", right: 8, top: 8, width: 6, height: 6, borderRadius: 3, backgroundColor: semantic.colors.accent }} />
              ) : null}
            </Pressable>
            ) : null}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={singleRole ? "Settings" : "Switch role"}
              onPress={() => router.push(singleRole ? "/player/settings" : "/player/workspace-switcher")}
            >
              <Avatar name={name} source={profile?.avatar_url} size={36} ringColor={semantic.colors.accent} ringWidth={2} />
              {singleRole ? null : (
              <View
                style={{
                  position: "absolute",
                  right: -2,
                  bottom: -2,
                  width: 16,
                  height: 16,
                  borderRadius: radius.full,
                  borderWidth: 1,
                  borderColor: semantic.colors.brand,
                  backgroundColor: semantic.colors.surface,
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <ChevronDown size={10} strokeWidth={3.5} color={semantic.colors.brand} />
              </View>
              )}
            </Pressable>
          </View>
        </View>

        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.lgx, flexWrap: "wrap" }}>
          {handicap != null ? <HandicapBadge grade={gradeFor(handicap)} index={handicap} /> : null}
          {roundsCount != null ? (
            <View style={{ borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.1)", paddingHorizontal: spacing.mdg, paddingVertical: 4 }}>
              <Text variant="meta" style={{ color: semantic.colors.textInverse, fontWeight: "600" }}>
                {roundsCount} {roundsCount === 1 ? "round" : "rounds"}
              </Text>
            </View>
          ) : null}
          {membershipNo ? (
            <View style={{ borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.1)", paddingHorizontal: spacing.mdg, paddingVertical: 4 }}>
              <Text variant="meta" tone="textInverseMuted" style={{ fontWeight: "600" }}>
                {membershipNo}
              </Text>
            </View>
          ) : null}
          {on("home_wallet_card") && on("wallet") ? (
          <>
          <Pressable
            accessibilityRole="button"
            onPress={() => router.push("/player/transactions")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.1)", paddingLeft: spacing.smd, paddingVertical: 4, paddingRight: spacing.smd }}
          >
            <Wallet size={12} strokeWidth={2.4} color={semantic.colors.accent} />
            <Text variant="meta" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>
              {walletBalance != null ? formatNaira(walletBalance) : "—"}
            </Text>
          </Pressable>
          <Pressable
            accessibilityRole="button" accessibilityLabel="Add funds to wallet"
            onPress={() => setShowTopup(true)}
            style={{ width: 20, height: 20, borderRadius: radius.full, backgroundColor: semantic.colors.accent, alignItems: "center", justifyContent: "center" }}
          >
            <Plus size={12} strokeWidth={3} color={semantic.colors.textOnGold} />
          </Pressable>
          </>
          ) : null}
        </View>
      </View>

      <View style={{ flex: 1, marginTop: -32, backgroundColor: semantic.colors.background, borderTopLeftRadius: 32, borderTopRightRadius: 32, paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5 }}>
        {/* Resume round: the app process was killed mid-round and the live
            view has been rebuilt from the backend's saved scores. */}
        {resumableRoundName ? (
          <Pressable
            accessibilityRole="button"
            onPress={() => router.push("/player/live-scoring")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl3, backgroundColor: semantic.colors.accentSoft, borderWidth: 1, borderColor: semantic.colors.accent, padding: spacing.lgx, marginBottom: spacing.lgx }}
          >
            <View style={{ width: 40, height: 40, borderRadius: radius.lg, backgroundColor: semantic.colors.accent, alignItems: "center", justifyContent: "center" }}>
              <Flag size={18} strokeWidth={2.4} color={semantic.colors.textOnGold} />
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Resume round</Text>
              <Text variant="caption" tone="textMuted">{resumableRoundName} — pick up where you left off</Text>
            </View>
            <ChevronRight size={18} strokeWidth={2.4} color={semantic.colors.textMuted} />
          </Pressable>
        ) : null}

        {/* Hero: active tee time (or placeholder countdown) */}
        <LinearGradient colors={["#2E8B57", "#1B5E3A", "#0D3B20"]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={{ borderRadius: radius.xl3, padding: spacing.lgx }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6, borderRadius: radius.sm, backgroundColor: semantic.colors.accent, paddingHorizontal: spacing.smd, paddingVertical: 2 }}>
              <Clock size={12} strokeWidth={3} color={semantic.colors.textOnGold} />
              <Text variant="caption" font="display" style={{ color: semantic.colors.textOnGold, textTransform: "uppercase", letterSpacing: 0.6, fontWeight: "700", fontSize: 10 }}>
                {activeHero ? "Tees off in" : "Next tee off"}
              </Text>
            </View>
            {activeHero ? (
              offline ? (
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs }}>
                  <CloudOff size={12} strokeWidth={2.8} color={semantic.colors.brandMuted} />
                  <Text variant="caption" font="display" style={{ color: semantic.colors.brandMuted, fontWeight: "700", fontSize: 10.5 }}>
                    Queued
                  </Text>
                </View>
              ) : (
                <Chip tone="paid" label={`Paid · ${formatNaira(activeHero.total_price)}`} />
              )
            ) : null}
          </View>

          {activeHero && target > 0 && target <= now ? (
            <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: 28, lineHeight: 34, fontWeight: "800", marginTop: spacing.mdg }}>
              {activeHero.starter_checked_in_at ? "Checked in · on the course" : "Tee time has started"}
            </Text>
          ) : (
          <View style={{ flexDirection: "row", alignItems: "flex-end", gap: spacing.smd, marginTop: spacing.mdg }}>
            <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: 44, lineHeight: 44, fontWeight: "800" }}>
              {String(cd.hours).padStart(2, "0")}
            </Text>
            <Text variant="body" tone="textInverseMuted" style={{ marginBottom: 6, fontWeight: "700" }}>hr</Text>
            <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: 44, lineHeight: 44, fontWeight: "800" }}>
              {String(cd.minutes).padStart(2, "0")}
            </Text>
            <Text variant="body" tone="textInverseMuted" style={{ marginBottom: 6, fontWeight: "700" }}>min</Text>
            <Text font="display" style={{ color: semantic.colors.accent, fontSize: 15, marginBottom: 2, fontWeight: "700" }}>
              {String(cd.seconds).padStart(2, "0")}s
            </Text>
          </View>
          )}

          {activeHero ? (
            <>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.lgx }}>
                <MapPin size={16} strokeWidth={2.4} color={semantic.colors.brandMuted} />
                <Text variant="body" style={{ color: semantic.colors.textInverse, fontWeight: "700", fontSize: 13 }}>
                  {activeHero.name ?? "Tee time"} · {activeHero.players_count} {activeHero.players_count === 1 ? "player" : "players"}
                </Text>
              </View>
              <Text variant="body" tone="textInverseMuted" style={{ fontSize: 12, marginLeft: 24, marginTop: 2 }}>
                {dateLabel(activeHero.tee_date)} · {timeShort(activeHero.tee_time)}
              </Text>
            </>
          ) : (
            <Text variant="body" style={{ color: semantic.colors.textInverse, fontWeight: "700", fontSize: 13, marginTop: spacing.lgx }}>
              No upcoming tee time
            </Text>
          )}

          {activeHero ? (
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderTopWidth: 1, borderTopColor: "rgba(255,255,255,0.1)", paddingTop: spacing.lgx, marginTop: spacing.lgx }}>
              <Text variant="caption" tone="textInverseMuted" style={{ fontSize: 11 }}>
                Ref {activeHero.booking_reference}
              </Text>
              <Pressable
                accessibilityRole="button"
                onPress={() => router.push({ pathname: "/player/booking-detail", params: { id: activeHero.booking_id ?? activeHero.id } })}
                style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, borderRadius: radius.xl, backgroundColor: semantic.colors.surface, paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg }}
              >
                <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700", fontSize: 12.5 }}>
                  {activeHero.starter_checked_in_at ? "Checked in" : "View booking"}
                </Text>
                <ChevronRight size={14} strokeWidth={3} color={semantic.colors.brand} />
              </Pressable>
            </View>
          ) : (
            <>
              <Text variant="body" tone="textInverseMuted" style={{ fontSize: 12, marginTop: spacing.smd }}>
                Book a tee time to see it here.
              </Text>
              <Pressable
                accessibilityRole="button"
                onPress={() => router.push("/player/book")}
                style={{ alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: spacing.smd, borderRadius: radius.xl, backgroundColor: semantic.colors.surface, paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg, marginTop: spacing.lgx }}
              >
                <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700", fontSize: 12.5 }}>Book a tee time</Text>
                <ChevronRight size={14} strokeWidth={3} color={semantic.colors.brand} />
              </Pressable>
            </>
          )}
        </LinearGradient>

        {/* Peek stack: additional upcoming tee times fade in behind the hero
            card. Tapping one previews it in the hero slot above (it snaps
            back to the closest tee time on its own after a few seconds). */}
        {peekedBookings.map((b, i) => (
          <Pressable
            key={b.id}
            accessibilityRole="button"
            onPress={() => setSelectedBookingId(b.id)}
            style={{
              marginTop: -14,
              marginHorizontal: 10 + i * 10,
              borderBottomLeftRadius: radius.xl3,
              borderBottomRightRadius: radius.xl3,
              backgroundColor: "#0D3B20",
              opacity: 1 - i * 0.28,
              paddingTop: 20,
              paddingBottom: spacing.mdg,
              paddingHorizontal: spacing.lgx,
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              zIndex: -i,
            }}
          >
            <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, fontWeight: "700" }}>
              {b.name ?? "Tee time"} · {dateLabel(b.tee_date)} · {timeShort(b.tee_time)}
            </Text>
            <Text variant="meta" style={{ color: semantic.colors.accent, fontWeight: "700" }}>
              {i === 0 ? "Also upcoming" : ""}
            </Text>
          </Pressable>
        ))}

        {/* Quick actions */}
        {on("home_quick_actions") ? (
        <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.lgx }}>
          {quickActions.filter((a) => on(a.feature)).map((a) => (
            <Pressable
              key={a.id}
              accessibilityRole="button"
              onPress={() => router.push(a.route)}
              style={{ flex: 1, alignItems: "center", gap: 6, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, paddingVertical: spacing.lgx }}
            >
              <a.icon size={18} strokeWidth={2.3} color={palette.fairway[700]} />
              <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 10.5 }}>{a.label}</Text>
            </Pressable>
          ))}
        </View>
        ) : null}

        {/* Live tournament score — opens the livescore sheet */}
        {on("home_live_scores") && on("tournament_scoreboard") && liveTournaments.live.length > 0 ? (
          <View style={{ marginTop: spacing.xl3 }}>
            <View
              style={{
                borderRadius: radius.xl,
                borderWidth: 1,
                borderColor: semantic.colors.border,
                backgroundColor: semantic.colors.surface,
                overflow: "hidden",
              }}
            >
              <View
                style={{
                  flexDirection: "row",
                  alignItems: "center",
                  gap: spacing.smd,
                  paddingHorizontal: spacing.lgx,
                  paddingVertical: spacing.mdg,
                  backgroundColor: semantic.colors.accentSoft,
                }}
              >
                <Radio size={13} strokeWidth={2.6} color={semantic.colors.accentStrong} />
                <Text variant="label" style={{ flex: 1, color: semantic.colors.accentStrong, fontSize: 13 }}>
                  Live now
                </Text>
              </View>

              {liveTournaments.live.slice(0, 3).map((t) => (
                <Pressable
                  key={t.id}
                  accessibilityRole="button"
                  accessibilityLabel={`Open live standings for ${t.name}`}
                  onPress={() => setLivescoreTournament(t)}
                  style={({ pressed }) => ({
                    flexDirection: "row",
                    alignItems: "center",
                    gap: spacing.mdg,
                    paddingHorizontal: spacing.lgx,
                    paddingVertical: spacing.lg,
                    borderTopWidth: 1,
                    borderTopColor: semantic.colors.borderLight,
                    backgroundColor: pressed ? semantic.colors.surfaceMuted : "transparent",
                  })}
                >
                  <Trophy size={17} strokeWidth={2.2} color={palette.fairway[700]} />
                  <View style={{ flex: 1 }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }} numberOfLines={1}>
                      {t.name}
                    </Text>
                    <Text variant="caption" tone="textMuted" numberOfLines={1}>
                      {t.number_of_rounds && t.number_of_rounds > 1
                        ? `${t.number_of_rounds}-round tournament`
                        : "Tournament in progress"}
                    </Text>
                  </View>
                  <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
                </Pressable>
              ))}

              {liveTournaments.live.length > 3 ? (
                <Pressable
                  accessibilityRole="button"
                  onPress={() => router.push("/player/tournaments")}
                  style={({ pressed }) => ({
                    flexDirection: "row",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: spacing.xs,
                    paddingVertical: spacing.mdg,
                    borderTopWidth: 1,
                    borderTopColor: semantic.colors.borderLight,
                    backgroundColor: pressed ? semantic.colors.surfaceMuted : "transparent",
                  })}
                >
                  <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.brand }}>
                    All tournaments
                  </Text>
                  <ChevronRight size={13} strokeWidth={2.6} color={semantic.colors.brand} />
                </Pressable>
              ) : null}
            </View>
          </View>
        ) : null}

        <SubscriptionBanner
          fallback={on("home_club_news") && on("club_news") ? <ClubNewsSection /> : null}
        />

        {/* Invitations */}
        {on("home_round_invitations") && on("rounds") ? (
        <>
        {invitesError && invites.length === 0 && !offline ? (
          <View style={{ marginTop: spacing.xl3 }}>
            <ErrorState compact title="Couldn't load round invitations" onRetry={loadInvites} />
          </View>
        ) : null}
        {invites.length > 0 ? (
          <View style={{ marginTop: spacing.xl3 }}>
            <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", marginBottom: spacing.mdg }}>
              <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Invitations</Text>
              <View style={{ borderRadius: radius.sm, backgroundColor: semantic.colors.accentSoft, paddingHorizontal: spacing.smd, paddingVertical: 2 }}>
                <Text variant="caption" font="display" style={{ color: semantic.colors.accentStrong, fontWeight: "700", fontSize: 10.5 }}>
                  {invites.length} new
                </Text>
              </View>
            </View>
            <View style={{ gap: spacing.mdg }}>
              {invites.map((invite) => {
                const busy = invitesBusy === invite.round_id;
                const inviter = invite.round?.created_by_account;
                const inviterName = inviter ? [inviter.first_name, inviter.last_name].filter(Boolean).join(" ") : null;
                return (
                  <View key={invite.id} style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
                    <View>
                      <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{invite.round?.name ?? "Round"}</Text>
                      <Text variant="caption" tone="textMuted">
                        {inviterName ? `${inviterName} invited you` : "You've been invited"}
                        {invite.round?.start_date ? ` · ${dateLabel(invite.round.start_date)}` : ""}
                        {invite.payment_required ? " · Green fee applies" : ""}
                      </Text>
                    </View>
                    <View style={{ flexDirection: "row", gap: spacing.mdg }}>
                      <Pressable
                        accessibilityRole="button"
                        disabled={busy}
                        onPress={() => respondToInvite(invite.round_id, false)}
                        style={{ flex: 1, alignItems: "center", borderRadius: radius.lg, borderWidth: 1, borderColor: semantic.colors.border, paddingVertical: spacing.mdg, opacity: busy ? 0.5 : 1 }}
                      >
                        <Text variant="meta" style={{ fontWeight: "700", color: semantic.colors.text }}>Decline</Text>
                      </Pressable>
                      <Pressable
                        accessibilityRole="button"
                        disabled={busy}
                        onPress={() => respondToInvite(invite.round_id, true)}
                        style={{ flex: 1, alignItems: "center", borderRadius: radius.lg, backgroundColor: semantic.colors.brand, paddingVertical: spacing.mdg, opacity: busy ? 0.5 : 1 }}
                      >
                        <Text variant="meta" style={{ fontWeight: "700", color: semantic.colors.textInverse }}>Accept</Text>
                      </Pressable>
                    </View>
                  </View>
                );
              })}
            </View>
          </View>
        ) : null}
        </>
        ) : null}

        {/* Upcoming tee times */}
        {on("home_upcoming_tee_times") ? (
        <>
        <View style={{ marginTop: spacing.xl3 }}>
          <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", marginBottom: spacing.mdg }}>
            <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Upcoming tee times</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/player/bookings")}>
              <Text variant="meta" font="display" style={{ color: semantic.colors.brand, fontSize: 12, fontWeight: "600" }}>See all</Text>
            </Pressable>
          </View>
          {upcoming.length === 0 ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => router.push("/player/book")}
              style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderStyle: "dashed", borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
            >
              <View style={{ width: 40, height: 40, borderRadius: radius.lg, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
                <CalendarPlus size={18} strokeWidth={2.4} color={semantic.colors.brand} />
              </View>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>No upcoming tee times</Text>
                <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>Book your next round to see it here.</Text>
              </View>
              <ChevronRight size={16} strokeWidth={2.8} color={semantic.colors.textMuted} />
            </Pressable>
          ) : (
            <View style={{ gap: spacing.mdg }}>
              {upcoming.map((t) => (
                <Pressable
                  key={t.id}
                  accessibilityRole="button"
                  onPress={() => router.push({ pathname: "/player/booking-detail", params: { id: t.id } })}
                  style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
                >
                  <View style={{ width: 52, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, paddingVertical: spacing.smd, alignItems: "center" }}>
                    <Text font="display" style={{ fontSize: 15, fontWeight: "800", color: semantic.colors.text }}>{timeShort(t.tee_time)}</Text>
                    <Text variant="caption" style={{ marginTop: 2, textTransform: "uppercase", color: semantic.colors.textMuted, fontSize: 9.5, fontWeight: "700" }}>
                      {t.tee_date ? new Date(`${t.tee_date}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "—"}
                    </Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text variant="body" numberOfLines={1} style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{t.name ?? "Tee time"}</Text>
                    <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>
                      {dateLabel(t.tee_date)} · {t.players_count} {t.players_count === 1 ? "player" : "players"}
                    </Text>
                  </View>
                  <View style={{ alignItems: "flex-end", gap: spacing.xs }}>
                    <Chip tone="paid" label="Paid" />
                    {offline ? <Chip tone="queued" label="Queued" /> : null}
                  </View>
                </Pressable>
              ))}
            </View>
          )}
        </View>
        </>
        ) : null}

        {/* Recent rounds */}
        {on("home_recent_rounds") && on("rounds") ? (
        <>
        <View style={{ marginTop: spacing.xl3 }}>
          <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", marginBottom: spacing.mdg }}>
            <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Recent rounds</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/player/rounds")}>
              <Text variant="meta" font="display" style={{ color: semantic.colors.brand, fontSize: 12, fontWeight: "600" }}>See all</Text>
            </Pressable>
          </View>
          {rounds.length === 0 ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => router.push("/player/play-setup")}
              style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderStyle: "dashed", borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
            >
              <View style={{ width: 40, height: 40, borderRadius: radius.lg, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                <TrendingUp size={18} strokeWidth={2.4} color={semantic.colors.textMuted} />
              </View>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>No rounds yet</Text>
                <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>Start a round and track your game.</Text>
              </View>
              <ChevronRight size={16} strokeWidth={2.8} color={semantic.colors.textMuted} />
            </Pressable>
          ) : (
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.border, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              {rounds.slice(0, 3).map((r, i) => (
                <Pressable
                  key={r.id}
                  accessibilityRole="button"
                  onPress={() =>
                    r.is_complete
                      ? router.push({ pathname: "/player/round-detail", params: { id: r.id } })
                      : void openRoundInLiveScoring(r.id)
                  }
                  style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.border }}
                >
                  <View style={{ flex: 1 }}>
                    <Text variant="body" numberOfLines={1} style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{r.name}</Text>
                    <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>{dateLabel(r.start_date ?? r.created_at)}</Text>
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    {r.is_complete ? <Chip tone="paid" label="Complete" /> : <Chip tone="queued" label="In progress" />}
                  </View>
                </Pressable>
              ))}
            </View>
          )}
        </View>
        </>
        ) : null}

        {/* Tournaments the player belongs to — venue, window, marshal */}
        {on("home_tournaments") && on("tournaments") ? <MyTournamentsSection registrations={myTournaments.active} /> : null}

        {/* Tournaments still open to this player, with a Join action */}
        {on("home_tournaments") && on("tournaments") ? (
        <JoinableTournamentsSection
          tournaments={joinable.joinable}
          joiningId={joinable.joiningId}
          joinErrors={joinable.joinErrors}
          onJoin={(id) => void joinable.join(id).then(myTournaments.reload)}
        />
        ) : null}
      </View>

      {/* Live standings sheet */}
      {livescoreTournament ? (
        <LivescoreSheet
          tournamentId={livescoreTournament.id}
          tournamentName={livescoreTournament.name}
          onClose={() => setLivescoreTournament(null)}
        />
      ) : null}

      {/* Top-up modal */}
      <Modal visible={showTopup} transparent animationType="slide" onRequestClose={() => { setShowTopup(false); reset(); }}>
        {/* A modal's window doesn't resize for the keyboard (Android too), so
            lift the sheet by the keyboard's height to keep "Other amount" visible. */}
        <KeyboardAvoidingView behavior="padding" style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.5)", justifyContent: "flex-end" }}>
          <View style={{ backgroundColor: semantic.colors.surface, borderTopLeftRadius: radius.xl3, borderTopRightRadius: radius.xl3, paddingHorizontal: spacing.xl, paddingTop: spacing.xl, paddingBottom: spacing.xl5 }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.xl }}>
              <Text variant="display" style={{ fontSize: 20, color: semantic.colors.text }}>Top up wallet</Text>
              <Pressable accessibilityRole="button" accessibilityLabel="Close" onPress={() => { setShowTopup(false); reset(); }} style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                <X size={16} strokeWidth={2.8} color={semantic.colors.textMuted} />
              </Pressable>
            </View>

            {walletBalance != null ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, marginBottom: spacing.xl }}>
                <Wallet size={16} strokeWidth={2.4} color={semantic.colors.brand} />
                <Text variant="body" tone="textMuted">Current balance</Text>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{formatNaira(walletBalance)}</Text>
              </View>
            ) : null}

            <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700", marginBottom: spacing.mdg }}>Select amount</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd, marginBottom: spacing.xl }}>
              {TOPUP_AMOUNTS.map((amt) => (
                <Pressable
                  key={amt}
                  accessibilityRole="button"
                  onPress={() => setTopupAmount(amt)}
                  style={{ paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg, borderRadius: radius.full, borderWidth: 1, borderColor: topupAmount === amt ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: topupAmount === amt ? semantic.colors.brandSoft : semantic.colors.surface }}
                >
                  <Text variant="body" style={{ fontWeight: "700", color: topupAmount === amt ? semantic.colors.brand : semantic.colors.text }}>
                    {formatNaira(amt)}
                  </Text>
                </Pressable>
              ))}
            </View>
            <View style={{ marginBottom: spacing.xl }}>
              <OtherTopupAmount amount={topupAmount} onChange={setTopupAmount} />
            </View>

            {topupError ? (
              <Text variant="caption" tone="danger" style={{ marginBottom: spacing.mdg }}>{topupError}</Text>
            ) : null}

            <Button
              label={topupBusy ? "Processing…" : topupAmount ? `Pay ${formatNaira(topupAmount)}` : "Select an amount"}
              disabled={!topupAmount || topupBusy}
              loading={topupBusy}
              onPress={() => void confirmTopup()}
            />
          </View>
        </KeyboardAvoidingView>
      </Modal>
      <ProfileCompletionPrompt />
    </RoleScreen>
  );
}
