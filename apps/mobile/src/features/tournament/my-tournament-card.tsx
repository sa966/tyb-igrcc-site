import React from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { CalendarClock, ChevronRight, MapPin, ShieldCheck, UserRound } from "lucide-react-native";
import { Chip, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { MyTournamentRegistration, MyTournamentRegistrationRound } from "@tyb/schema";

/** "12 Mar 2026" from an ISO date, or null when it can't be parsed. */
function dayLabel(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

/** A compact "12 Mar – 15 Mar" window, collapsing to one date when equal. */
function windowLabel(start?: string | null, end?: string | null): string | null {
  const s = dayLabel(start);
  const e = dayLabel(end);
  if (s && e && s !== e) return `${s} – ${e}`;
  return s ?? e;
}

/** Next round by round number that hasn't finished, else the first round. */
function nextRound(r: MyTournamentRegistration) {
  const rounds = r.tournament_rounds ?? [];
  if (rounds.length === 0) return null;
  return rounds.find((x: MyTournamentRegistrationRound) => !x.is_complete) ?? rounds[0];
}

function roleChip(r: MyTournamentRegistration) {
  const role = (r.registration_role ?? "player").toLowerCase();
  if (role === "marshal") return <Chip tone="online" label="Marshal" />;
  if (role === "official") return <Chip tone="online" label="Official" />;
  if (role === "spectator") return <Chip tone="muted" label="Spectator" />;
  const pending = (r.registration_status ?? "").toLowerCase() !== "confirmed";
  return pending ? <Chip tone="queued" label="Pending" /> : <Chip tone="paid" label="Confirmed" />;
}

/**
 * A tournament the account belongs to, rendered on the player home screen below
 * recent rounds. Deliberately verbose — the point is that a player can answer
 * "where am I playing, when, and who is marshalling" without opening anything.
 *
 * Tapping opens the tournament's live standings, which is also the destination
 * the `tournament_assignment` deep link resolves to.
 */
export function MyTournamentCard({ registration }: { registration: MyTournamentRegistration }) {
  const name = registration.tournament_name ?? "Tournament";
  const where = registration.course_name ?? registration.venue_name ?? null;
  const when = windowLabel(registration.start_date, registration.end_date);
  const round = nextRound(registration);
  const marshals = (registration.marshal_names ?? []).filter(Boolean);

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${name}${where ? `, ${where}` : ""}${when ? `, ${when}` : ""}`}
      onPress={() =>
        router.push({
          pathname: "/player/tournament-scoreboard",
          params: {
            tournamentId: registration.tournament_id,
            tournamentName: name,
            ...(round?.round_number ? { round: String(round.round_number) } : {}),
          },
        })
      }
      style={{
        borderRadius: radius.xl,
        borderWidth: 1,
        borderColor: semantic.colors.border,
        backgroundColor: semantic.colors.surface,
        padding: spacing.lgx,
        gap: spacing.mdg,
      }}
    >
      {/* Header: name + status chip */}
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
        <View style={{ flex: 1 }}>
          <Text variant="body" numberOfLines={1} style={{ fontWeight: "800", color: semantic.colors.text, fontSize: 14 }}>
            {name}
          </Text>
          <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>
            {registration.number_of_rounds ?? registration.tournament_rounds?.length ?? 1} round
            {(registration.number_of_rounds ?? registration.tournament_rounds?.length ?? 1) === 1 ? "" : "s"}
            {registration.holes_per_round ? ` · ${registration.holes_per_round} holes` : ""}
          </Text>
        </View>
        {roleChip(registration)}
        <ChevronRight size={16} strokeWidth={2.8} color={semantic.colors.textMuted} />
      </View>

      {/* Where and when — the two facts a player checks most */}
      {where || when ? (
        <View style={{ gap: spacing.smd }}>
          {where ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
              <MapPin size={13} strokeWidth={2.4} color={semantic.colors.brand} />
              <Text variant="caption" tone="textMuted" style={{ flex: 1, fontSize: 12 }} numberOfLines={2}>
                {where}
              </Text>
            </View>
          ) : null}
          {when ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
              <CalendarClock size={13} strokeWidth={2.4} color={semantic.colors.brand} />
              <Text variant="caption" tone="textMuted" style={{ flex: 1, fontSize: 12 }}>
                {when}
              </Text>
            </View>
          ) : null}
        </View>
      ) : null}

      {/* Next round */}
      {round ? (
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: spacing.mdg,
            borderRadius: radius.lg,
            backgroundColor: semantic.colors.surfaceMuted,
            paddingVertical: spacing.mdg,
            paddingHorizontal: spacing.lgx,
          }}
        >
          <Text variant="caption" tone="brand" style={{ fontWeight: "800", fontSize: 11.5 }}>
            ROUND {round.round_number}
            {round.is_final_round ? " · FINAL" : ""}
          </Text>
          <Text variant="caption" tone="textMuted" style={{ flex: 1, fontSize: 11.5 }} numberOfLines={1}>
            {[dayLabel(round.round_date), round.start_time?.slice(0, 5)]
              .filter(Boolean)
              .join(" · ") || round.round_name || "Details to follow"}
          </Text>
          {round.is_complete ? <Chip tone="muted" label="Done" /> : null}
        </View>
      ) : null}

      {/* Who is marshalling */}
      <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.mdg }}>
        {marshals.length > 0 ? (
          <ShieldCheck size={13} strokeWidth={2.4} color={semantic.colors.brand} />
        ) : (
          <UserRound size={13} strokeWidth={2.4} color={semantic.colors.textMuted} />
        )}
        <View style={{ flex: 1 }}>
          <Text variant="caption" tone="textMuted" style={{ fontSize: 11 }}>
            {marshals.length > 0
              ? `Marshal${marshals.length === 1 ? "" : "s"}: ${marshals.join(", ")}`
              : "Marshal not yet assigned"}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

/** Section wrapper: renders the list of tournament cards, or nothing. */
export function MyTournamentsSection({
  registrations,
  onSeeAll,
}: {
  registrations: MyTournamentRegistration[];
  onSeeAll?: () => void;
}) {
  if (registrations.length === 0) return null;
  return (
    <View style={{ marginTop: spacing.xl3, gap: spacing.mdg }}>
      <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" }}>
        <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Your tournaments</Text>
        {onSeeAll ? (
          <Pressable accessibilityRole="button" onPress={onSeeAll}>
            <Text variant="meta" font="display" style={{ color: semantic.colors.brand, fontSize: 12, fontWeight: "600" }}>
              See all
            </Text>
          </Pressable>
        ) : null}
      </View>
      {registrations.slice(0, 3).map((r) => (
        <MyTournamentCard key={r.tournament_id} registration={r} />
      ))}
    </View>
  );
}