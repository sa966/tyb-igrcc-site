import React, { useEffect, useState } from "react";
import { View } from "react-native";
import { Avatar, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { TeeTimeFlightPlayer } from "@tyb/schema";
import { client } from "../../lib/client";

/**
 * "In your flight" shows the booked golfers and their current membership.
 * Shown on the booking detail and the New game setup, matching the confirm
 * booking screen. Renders nothing until it has at least one player.
 */
export function FlightRoster({
  teeTimeId,
  selfAccountId,
  title = "In your flight",
}: {
  teeTimeId?: string | null;
  /** Marks this account as "(You)" in the list. */
  selfAccountId?: string | null;
  title?: string;
}) {
  const [players, setPlayers] = useState<TeeTimeFlightPlayer[]>([]);

  useEffect(() => {
    if (!teeTimeId) return;
    let active = true;
    client()
      .getTeeTimeFlight(teeTimeId)
      .then((list) => active && setPlayers(Array.isArray(list) ? list : []))
      .catch(() => active && setPlayers([]));
    return () => {
      active = false;
    };
  }, [teeTimeId]);

  if (players.length === 0) return null;

  return (
    <View style={{ gap: spacing.mdg }}>
      <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700" }}>
        {title} · {players.length}
      </Text>
      {players.map((player, index) => (
        <FlightPlayerRow
          key={player.account_id ?? `guest-${index}`}
          player={player}
          isYou={Boolean(selfAccountId && selfAccountId === player.account_id)}
        />
      ))}
    </View>
  );
}

export function FlightPlayerRow({ player, isYou = false }: {
  player: TeeTimeFlightPlayer;
  isYou?: boolean;
}) {
  const isMember = player.is_member === true;
  const label = !player.account_id ? "Guest" : isMember ? "Member" :
    (player.is_member === false || player.is_guest) ? "Non-member" : "Player";

  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}>
      <Avatar name={player.name} source={player.avatar_url ?? undefined} size={32} />
      <View style={{ flex: 1 }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
          {player.name}{isYou ? " (You)" : ""}
        </Text>
        {isMember && player.membership_number ? (
          <Text variant="caption" tone="textMuted">{player.membership_number}</Text>
        ) : null}
      </View>
      <View style={{ paddingHorizontal: spacing.smd, paddingVertical: spacing.xs / 2, borderRadius: radius.full, backgroundColor: isMember ? semantic.colors.brandSoft : semantic.colors.surfaceMuted }}>
        <Text variant="caption" style={{ fontWeight: "700", color: isMember ? semantic.colors.brand : semantic.colors.textMuted }}>
          {label}
        </Text>
      </View>
    </View>
  );
}
