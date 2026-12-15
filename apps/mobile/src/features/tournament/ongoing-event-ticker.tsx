import React from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ChevronRight } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { fontSize, fontWeights, radius, semantic, spacing, wideTrackingFor } from "@tyb/tokens";
import type { Tournament } from "@tyb/schema";

/**
 * Slim "ongoing event" ticker for the top of the player home hero. Shows the
 * current live tournament and opens its live scoreboard on tap. Renders nothing
 * when no tournament is live. Sits on the brand-green hero, so it uses the
 * inverse/glass palette.
 */
export function OngoingEventTicker({ event }: { event?: Tournament | null }) {
  if (!event?.id) return null;
  const name = event.name ?? "Live tournament";
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Ongoing event: ${name}. Open the live scoreboard.`}
      onPress={() =>
        router.push({
          pathname: "/player/tournament-scoreboard",
          params: { tournamentId: String(event.id), tournamentName: name },
        })
      }
      pressScale={0.98}
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.smd,
        backgroundColor: semantic.colors.inverseGlass,
        borderRadius: radius.full,
        paddingVertical: spacing.smd,
        paddingHorizontal: spacing.mdg,
        marginBottom: spacing.lg,
      }}
    >
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs }}>
        <View
          style={{
            width: spacing.sm,
            height: spacing.sm,
            borderRadius: radius.full,
            backgroundColor: semantic.colors.accent,
          }}
        />
        <Text
          variant="eyebrow"
          font="display"
          style={{
            color: semantic.colors.accentSoft,
            textTransform: "uppercase",
            letterSpacing: wideTrackingFor(fontSize.sm),
          }}
        >
          Ongoing
        </Text>
      </View>
      <Text
        numberOfLines={1}
        style={{ flex: 1, color: semantic.colors.textInverse, fontWeight: fontWeights.medium }}
      >
        {name}
      </Text>
      <ChevronRight size={18} strokeWidth={2.4} color={semantic.colors.textInverseMuted} />
    </Pressable>
  );
}
