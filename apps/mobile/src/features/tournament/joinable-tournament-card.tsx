import React from "react";
import { ActivityIndicator, View } from "react-native";
import { router } from "expo-router";
import { CalendarClock, MapPin, Ticket, Users } from "lucide-react-native";
import { Chip, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { JoinableTournament } from "@tyb/schema";

/** "12 Mar 2026" from an ISO date, or null when it can't be parsed. */
function dayLabel(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** A compact "12 Mar – 15 Mar" window, collapsing to one date when equal. */
function windowLabel(start?: string | null, end?: string | null): string | null {
  const s = dayLabel(start);
  const e = dayLabel(end);
  if (s && e && s !== e) return `${s} – ${e}`;
  return s ?? e;
}

/** True when the event charges members and non-members different fees. */
function hasTieredFees(t: Pick<JoinableTournament, "entry_fee" | "entry_fee_member" | "entry_fee_non_member">): boolean {
  const base = Number(t.entry_fee ?? 0);
  const member = t.entry_fee_member != null && t.entry_fee_member !== "" ? Number(t.entry_fee_member) : base;
  const nonMember = t.entry_fee_non_member != null && t.entry_fee_non_member !== "" ? Number(t.entry_fee_non_member) : base;
  return member !== nonMember;
}

/** Entry fee as currency, or null for a free event. */
function feeLabel(entryFee?: string | number | null, currency?: string | null): string | null {
  const amount = Number(entryFee ?? 0);
  if (!Number.isFinite(amount) || amount <= 0) return "Free entry";
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: (currency || "NGN").toUpperCase(),
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${amount} ${currency || "NGN"}`;
  }
}

/** Members-only and non-members-only need to be visible before tapping Join. */
function participationChip(t: JoinableTournament) {
  switch (t.participation_type) {
    case "members_only":
      return <Chip tone="paid" label="Members only" />;
    case "non_members_only":
      return <Chip tone="accent" label="Non-members only" />;
    default:
      return null;
  }
}

/**
 * A tournament the account can enter, with a Join button on the player home
 * screen.
 *
 * The backend has already confirmed this account is eligible and that the field
 * is not full, so the button cannot offer a join the server would reject. What it
 * cannot know is the outcome, so a failed join surfaces its own message on the
 * card rather than disappearing.
 */
export function JoinableTournamentCard({
  tournament,
  joining,
  error,
  onJoin,
}: {
  tournament: JoinableTournament;
  joining: boolean;
  error?: string;
  onJoin: (tournamentId: string) => void;
}) {
  const name = tournament.name ?? "Tournament";
  const where = tournament.course_name ?? tournament.venue_name ?? null;
  const when = windowLabel(tournament.start_date, tournament.end_date);
  // The fee this golfer pays: members and non-members can be charged
  // differently (resolved server-side on the event's start date).
  const yourFee = tournament.your_entry_fee ?? tournament.entry_fee;
  const tierFee = feeLabel(yourFee, tournament.currency);
  const fee =
    tierFee && tierFee !== "Free entry" && tournament.your_fee_tier && hasTieredFees(tournament)
      ? `${tierFee} (${tournament.your_fee_tier === "member" ? "member" : "non-member"} rate)`
      : tierFee;
  const chip = participationChip(tournament);
  const requiresApproval = tournament.registration_requires_approval !== false;

  return (
    <View
      style={{
        borderRadius: radius.xl,
        borderWidth: 1,
        borderColor: semantic.colors.border,
        backgroundColor: semantic.colors.surface,
        padding: spacing.lgx,
        gap: spacing.mdg,
      }}
    >
      {/* Header: name + restriction chip. Tapping opens the tournament. */}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${name}${where ? `, ${where}` : ""}${when ? `, ${when}` : ""}`}
        onPress={() =>
          router.push({
            pathname: "/player/tournament-detail",
            params: { tournamentId: tournament.id, tournamentName: name },
          })
        }
        style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}
      >
        <View style={{ flex: 1 }}>
          <Text
            variant="body"
            numberOfLines={1}
            style={{ fontWeight: "800", color: semantic.colors.text, fontSize: 14 }}
          >
            {name}
          </Text>
          <Text variant="caption" tone="textMuted" style={{ fontSize: 11.5 }}>
            {tournament.number_of_rounds ?? 1} round
            {(tournament.number_of_rounds ?? 1) === 1 ? "" : "s"}
            {fee ? ` · ${fee}` : ""}
          </Text>
        </View>
        {chip}
      </Pressable>

      {/* Where and when */}
      {where || when ? (
        <View style={{ gap: spacing.smd }}>
          {where ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
              <MapPin size={13} strokeWidth={2.4} color={semantic.colors.brand} />
              <Text
                variant="caption"
                tone="textMuted"
                style={{ flex: 1, fontSize: 12 }}
                numberOfLines={2}
              >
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

      {/* Field size, when the tournament is capped */}
      {tournament.spots_left != null ? (
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          <Users size={13} strokeWidth={2.4} color={semantic.colors.textMuted} />
          <Text variant="caption" tone="textMuted" style={{ flex: 1, fontSize: 11.5 }}>
            {tournament.spots_left === 1
              ? "1 spot left"
              : `${tournament.spots_left} spots left`}
            {tournament.registered_count > 0
              ? ` · ${tournament.registered_count} entered`
              : ""}
          </Text>
        </View>
      ) : null}

      {error ? (
        <Text variant="caption" tone="danger" style={{ fontSize: 11.5 }}>
          {error}
        </Text>
      ) : null}

      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Join ${name}`}
        accessibilityState={{ busy: joining, disabled: joining }}
        disabled={joining}
        onPress={() => onJoin(tournament.id)}
        style={{
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "center",
          gap: spacing.smd,
          borderRadius: radius.lg,
          backgroundColor: joining ? semantic.colors.surfaceMuted : semantic.colors.brand,
          paddingVertical: spacing.mdg,
          paddingHorizontal: spacing.lgx,
        }}
      >
        {joining ? (
          <ActivityIndicator size="small" color={semantic.colors.brand} />
        ) : (
          <Ticket size={14} strokeWidth={2.6} color={semantic.colors.textInverse} />
        )}
        <Text
          variant="label"
          style={{
            color: joining ? semantic.colors.textMuted : semantic.colors.textInverse,
            fontSize: 12.5,
            fontWeight: "800",
          }}
        >
          {joining
            ? "Joining…"
            : requiresApproval
              ? "Request to join"
              : "Join tournament"}
        </Text>
      </Pressable>

      {requiresApproval ? (
        <Text variant="caption" tone="textMuted" style={{ fontSize: 11 }}>
          Joins are reviewed by the club before you are confirmed.
        </Text>
      ) : null}
    </View>
  );
}

/** Section wrapper: renders the list of joinable tournaments, or nothing. */
export function JoinableTournamentsSection({
  tournaments,
  joiningId,
  joinErrors,
  onJoin,
}: {
  tournaments: JoinableTournament[];
  joiningId: string | null;
  joinErrors: Record<string, string>;
  onJoin: (tournamentId: string) => void;
}) {
  if (tournaments.length === 0) return null;
  return (
    <View style={{ marginTop: spacing.xl3, gap: spacing.mdg }}>
      <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>
        Join a tournament
      </Text>
      {tournaments.slice(0, 3).map((t) => (
        <JoinableTournamentCard
          key={t.id}
          tournament={t}
          joining={joiningId === t.id}
          error={joinErrors[t.id]}
          onJoin={onJoin}
        />
      ))}
    </View>
  );
}