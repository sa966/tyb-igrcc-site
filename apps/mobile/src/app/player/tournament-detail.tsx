import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import {
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Flag,
  TriangleAlert,
  Trophy,
  Users,
} from "lucide-react-native";
import { BottomAction, Button, Chip, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { MyTournamentRegistration, Tournament, TournamentRound } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { dateLabel } from "../../features/player/home-data";
import {
  dateRangeLabel,
  isRegistrationOpen,
  registrationStatusLabel,
  tournamentFormatLabel,
  tournamentStatusLabel,
} from "../../lib/labels";
import { errorText } from "../../lib/errors";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

function statusTone(status: string): "online" | "muted" | "brand" {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "in_progress" || s === "open_registration" || s === "confirmed") return "online";
  if (s === "completed" || s === "cancelled") return "muted";
  return "brand";
}

/** The tournament window, tolerating the `start_date`/`starts_at` split. */
function tournamentDateRange(t: Tournament | null | undefined): string | null {
  return dateRangeLabel(t?.start_date ?? t?.starts_at, t?.end_date ?? t?.ends_at);
}

/** Rounds are created one at a time by the club, so the planned count can
 *  run ahead of the rounds that exist; the rest are listed as unscheduled. */
type RoundSlot = { round_number: number; round: TournamentRound | null };

function roundSlots(rounds: TournamentRound[], planned: number): RoundSlot[] {
  const byNumber = new Map(rounds.map((r) => [r.round_number, r]));
  const total = Math.max(planned, ...rounds.map((r) => r.round_number ?? 0), 0);
  return Array.from({ length: total }, (_, i) => ({ round_number: i + 1, round: byNumber.get(i + 1) ?? null }));
}

/**
 * My tournament entry — registration status, rounds, entry fee payment, and a
 * link through to live standings.
 */
export default function PlayerTournamentDetailScreen() {
  const { workspace } = useAuth();
  const params = useLocalSearchParams<{ tournamentId?: string; tournamentName?: string }>();
  const tournamentId = params.tournamentId ?? "";

  const [tournament, setTournament] = useState<Tournament | null>(null);
  const [registration, setRegistration] = useState<MyTournamentRegistration | null>(null);
  const [rounds, setRounds] = useState<TournamentRound[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!tournamentId) {
      setLoading(false);
      return;
    }
    setError(null);
    try {
      const [t, regs] = await Promise.all([
        client().getTournament(tournamentId).catch(() => null),
        client().getMyTournamentRegistrations().catch(() => null),
      ]);
      // A failed refresh keeps what's already shown.
      setTournament((prev) => t ?? prev);
      if (regs) setRegistration(regs.find((r) => r.tournament_id === tournamentId) ?? null);
      if (t) {
        client()
          .getTournamentRounds(tournamentId)
          .then(setRounds)
          .catch(() => setRounds([]));
      }
    } catch (e) {
      setError(errorText(e, "Failed to load tournament"));
    } finally {
      setLoading(false);
    }
  }, [tournamentId]);

  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  async function register() {
    setBusy(true);
    setError(null);
    try {
      await client().registerForTournament(tournamentId, "player");
      await load();
    } catch (e) {
      setError(errorText(e, "Registration failed"));
    } finally {
      setBusy(false);
    }
  }

  const name = tournament?.name ?? params.tournamentName ?? "Tournament";
  // What this golfer pays: the API resolves member vs non-member pricing
  // (membership on the event's start date) into `your_entry_fee`.
  const fee = Number(tournament?.your_entry_fee ?? tournament?.entry_fee ?? 0);
  const memberFee = tournament?.entry_fee_member;
  const nonMemberFee = tournament?.entry_fee_non_member;
  const tiered =
    tournament != null &&
    Number(memberFee ?? tournament.entry_fee ?? 0) !== Number(nonMemberFee ?? tournament.entry_fee ?? 0);
  const feeTierNote = tiered
    ? tournament?.your_fee_tier === "member"
      ? "Member rate"
      : "Non-member rate"
    : null;
  const confirmed = registration?.registration_status === "confirmed";
  const registrationOpen = isRegistrationOpen(tournament?.status);
  const plannedRounds = tournament?.number_of_rounds ?? (rounds.length || 1);
  const slots = roundSlots(rounds, plannedRounds);
  const scheduledCount = slots.filter((x) => x.round).length;

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="scoreboard"
      statusBar="light"
      background="brand"
      onRefresh={load}
      footer={
        <BottomAction
          hint={
            !registration
              ? registrationOpen
                ? "Register to reserve your place."
                : "Registration isn't open for this event."
              : confirmed
                ? "You're confirmed."
                : "Your entry is pending confirmation by the club."
          }
        >
          <View style={{ gap: spacing.mdg }}>
            {!registration && registrationOpen ? (
              <Button
                tone="brand"
                icon={Trophy}
                label="Register for this event"
                loading={busy}
                onPress={() => void register()}
              />
            ) : (
              <Button
                tone="brand"
                icon={ChevronRight}
                label="Live standings"
                onPress={() =>
                  router.push({
                    pathname: "/player/tournament-scoreboard",
                    params: { tournamentId, tournamentName: name },
                  })
                }
              />
            )}
            <Button
              tone="outline"
              icon={ChevronLeft}
              label="Back to tournaments"
              onPress={() => router.replace("/player/tournaments")}
            />
          </View>
        </BottomAction>
      }
    >
      <View
        style={{
          backgroundColor: semantic.colors.brand,
          paddingHorizontal: spacing.xl,
          paddingTop: spacing.lg,
          paddingBottom: spacing.xl5,
        }}
      >
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Back"
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/tournaments"))}
            style={{
              width: 36,
              height: 36,
              borderRadius: radius.full,
              backgroundColor: "rgba(255,255,255,0.1)",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <ChevronLeft size={16} strokeWidth={2.8} color={semantic.colors.textInverse} />
          </Pressable>
          <View style={{ flex: 1 }}>
            <Text variant="caption" tone="textInverseMuted" style={{ fontWeight: "700" }}>
              {registration ? "MY ENTRY" : "TOURNAMENT"}
            </Text>
            <Text variant="heading" style={{ color: semantic.colors.textInverse }} numberOfLines={2}>
              {name}
            </Text>
          </View>
          <Trophy size={20} strokeWidth={2.2} color={semantic.colors.accent} />
        </View>

        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.lgx, flexWrap: "wrap" }}>
          {tournament ? <Chip tone={statusTone(tournament.status)} label={tournamentStatusLabel(tournament.status)} /> : null}
          {registration ? (
            <Chip
              tone={statusTone(registration.registration_status)}
              label={`Entry ${registrationStatusLabel(registration.registration_status).toLowerCase()}`}
            />
          ) : null}
        </View>
      </View>

      <View
        style={{
          flex: 1,
          backgroundColor: semantic.colors.background,
          borderTopLeftRadius: 28,
          borderTopRightRadius: 28,
          paddingHorizontal: spacing.xl,
          paddingTop: spacing.xl5,
          paddingBottom: spacing.xl5,
          gap: spacing.lgx,
        }}
      >
        {error ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
            <TriangleAlert size={14} strokeWidth={2.4} color={semantic.colors.danger} />
            <Text variant="caption" tone="danger" style={{ flex: 1 }}>{error}</Text>
          </View>
        ) : null}

        {loading ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <ActivityIndicator size="small" color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading entry…</Text>
          </View>
        ) : (
          <>
            {tournament?.description ? (
              <Text variant="body" tone="textMuted">{tournament.description}</Text>
            ) : null}

            <View
              style={{
                borderRadius: radius.xl,
                borderWidth: 1,
                borderColor: semantic.colors.borderLight,
                backgroundColor: semantic.colors.surface,
                overflow: "hidden",
              }}
            >
              <Row label="Format" value={tournament?.format ? tournamentFormatLabel(tournament.format) : "—"} />
              <Row
                label="Rounds"
                value={
                  scheduledCount < plannedRounds
                    ? `${plannedRounds} · ${scheduledCount} scheduled`
                    : String(plannedRounds)
                }
              />
              <Row label="Holes" value={String(tournament?.holes_per_round ?? 18)} />
              <Row
                label="Dates"
                value={
                  tournamentDateRange(tournament)
                    ? tournamentDateRange(tournament)!
                    : "—"
                }
              />
              <Row
                label="Entry fee"
                value={
                  fee > 0
                    ? `₦${fee.toLocaleString("en-NG")}${feeTierNote ? ` · ${feeTierNote}` : ""}`
                    : "Free"
                }
                icon={fee > 0 ? CreditCard : undefined}
                last
              />
            </View>

            {fee > 0 && confirmed ? (
              <View
                style={{
                  borderRadius: radius.xl,
                  borderWidth: 1,
                  borderColor: semantic.colors.borderLight,
                  backgroundColor: semantic.colors.surface,
                  padding: spacing.lgx,
                  gap: spacing.smd,
                }}
              >
                <Text variant="body" style={{ fontWeight: "800", color: semantic.colors.text }}>
                  Entry fee due
                </Text>
                <Text variant="caption" tone="textMuted">
                  ₦{fee.toLocaleString("en-NG")} for this event. Pay at the club office or
                  in the app to secure your place.
                </Text>
              </View>
            ) : null}

            {slots.length > 0 ? (
              <View style={{ gap: spacing.mdg }}>
                <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700" }}>
                  Rounds
                </Text>
                {slots.map(({ round_number, round: r }) => {
                  const date = r?.round_date ?? r?.scheduled_date ?? null;
                  return (
                    <View
                      key={r?.id ?? `slot-${round_number}`}
                      style={{
                        flexDirection: "row",
                        alignItems: "center",
                        gap: spacing.mdg,
                        borderRadius: radius.xl,
                        borderWidth: 1,
                        borderColor: semantic.colors.borderLight,
                        backgroundColor: r ? semantic.colors.surface : semantic.colors.surfaceMuted,
                        padding: spacing.lgx,
                      }}
                    >
                      <View
                        style={{
                          width: 36,
                          height: 36,
                          borderRadius: radius.full,
                          backgroundColor: r ? semantic.colors.brandSoft : semantic.colors.surface,
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        <Text font="display" style={{ fontSize: 14, fontWeight: "900", color: r ? semantic.colors.brand : semantic.colors.textMuted }}>
                          {round_number}
                        </Text>
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: r ? semantic.colors.text : semantic.colors.textMuted }} numberOfLines={1}>
                          Round {round_number} of {slots.length}
                        </Text>
                        <Text variant="caption" tone="textMuted">
                          {r
                            ? `${r.holes_per_round ?? tournament?.holes_per_round ?? 18} holes${date ? ` · ${dateLabel(date)}` : ""}${r.is_complete ? " · Complete" : ""}`
                            : "Not scheduled yet"}
                        </Text>
                      </View>
                      {r ? <Flag size={16} strokeWidth={2.2} color={semantic.colors.textMuted} /> : null}
                    </View>
                  );
                })}
              </View>
            ) : null}

            {!registration ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                <Users size={15} strokeWidth={2.4} color={semantic.colors.textMuted} />
                <Text variant="caption" tone="textMuted" style={{ flex: 1 }}>
                  {registrationOpen
                    ? "You have not registered for this event yet."
                    : "You're not entered in this event. Registration isn't open."}
                </Text>
              </View>
            ) : null}
          </>
        )}
      </View>
    </RoleScreen>
  );
}

function Row({
  label,
  value,
  icon: Icon,
  last,
}: {
  label: string;
  value: string;
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  last?: boolean;
}) {
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        justifyContent: "space-between",
        paddingHorizontal: spacing.lgx,
        paddingVertical: spacing.mdg,
        borderBottomWidth: last ? 0 : 1,
        borderBottomColor: semantic.colors.borderLight,
      }}
    >
      <Text variant="caption" tone="textMuted">{label}</Text>
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{value}</Text>
        {Icon ? <Icon size={14} strokeWidth={2.4} color={semantic.colors.textMuted} /> : null}
      </View>
    </View>
  );
}