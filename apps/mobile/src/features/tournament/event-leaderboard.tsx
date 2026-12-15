import React, { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Trophy } from "lucide-react-native";
import { Button, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { EventBoard } from "../leaderboard/EventBoard";
import { useLiveTournaments } from "./use-live-tournaments";
import type { Round } from "@tyb/schema";
import { client } from "../../lib/client";
import { roundDisplayName } from "../../lib/labels";
import { cardDate } from "../round/ScorecardCard";

/**
 * Scoreboard tab when the golfer has no casual round of their own going:
 * the live event leaderboard (e.g. a PGA PAT qualifier) — event and round,
 * every player's position, today, thru and total, with a hole-by-hole card
 * per player. Events are scored by marshals, so a player in one never has a
 * phone-side "active round", which is why the tab used to show nothing.
 */
export function EventLeaderboard() {
  const { live, loading } = useLiveTournaments();
  const [picked, setPicked] = useState<string | null>(null);
  const event = live.find((t) => t.id === picked) ?? live[0] ?? null;
  const [past, setPast] = useState<Round[]>([]);
  useEffect(() => {
    client()
      .getRounds(1, 20)
      .then((rows) => setPast((rows ?? []).filter((r) => r.is_complete).slice(0, 10)))
      .catch(() => {});
  }, []);

  if (!event) {
    return (
      <ScrollView
        style={{ backgroundColor: semantic.colors.brand }}
        // Start a round stays at the top; past rounds scroll under it, clear of the tab bar.
        contentContainerStyle={{ flexGrow: 1, justifyContent: past.length ? "flex-start" : "center", padding: spacing.xl, paddingBottom: 140, gap: spacing.xl3 }}
      >
        <View style={{ alignItems: "center", gap: spacing.lgx }}>
          <View style={{ width: 64, height: 64, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.12)", alignItems: "center", justifyContent: "center" }}>
            <Trophy size={28} strokeWidth={2.2} color={semantic.colors.accent} />
          </View>
          <Text variant="heading" style={{ color: semantic.colors.textInverse, textAlign: "center" }}>
            {loading ? "Looking for live events…" : "Nothing live right now"}
          </Text>
          <Text variant="body" tone="textInverseMuted" style={{ textAlign: "center" }}>
            Start a round to see your group&apos;s leaderboard, or check the tournaments list for upcoming events.
          </Text>
          <Button label="Start a round" onPress={() => router.push("/player/play-setup")} style={{ alignSelf: "stretch" }} />
          <Button
            tone="outline"
            label="Tournaments"
            labelStyle={{ color: semantic.colors.textInverse }}
            iconColor={semantic.colors.textInverse}
            style={{ borderColor: semantic.colors.textInverse, alignSelf: "stretch" }}
            onPress={() => router.push("/player/tournaments")}
          />
        </View>
        {past.length ? (
          <View style={{ gap: spacing.smd }}>
            <Text variant="label" style={{ color: semantic.colors.textInverse }}>Past rounds</Text>
            {past.map((r) => (
              <Pressable
                key={r.id}
                accessibilityRole="button"
                onPress={() => router.push({ pathname: "/player/round-detail", params: { id: r.id } })}
                style={{ borderRadius: radius.xl, backgroundColor: "rgba(255,255,255,0.12)", padding: spacing.lgx }}
              >
                <Text variant="body" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>{roundDisplayName(r.name)}</Text>
                <Text variant="caption" tone="textInverseMuted">{cardDate(r.start_date)} · View scorecard</Text>
              </Pressable>
            ))}
          </View>
        ) : null}
      </ScrollView>
    );
  }

  return (
    <EventBoard
      key={event.id}
      tournamentId={event.id}
      fallbackName={event.name}
      headerExtra={
        live.length > 1 ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd }}>
            {live.map((t) => {
              const active = t.id === event.id;
              return (
                <Pressable
                  key={t.id}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                  onPress={() => setPicked(t.id)}
                  style={{
                    borderRadius: radius.full,
                    borderWidth: 1,
                    borderColor: active ? semantic.colors.textInverse : "rgba(255,255,255,0.35)",
                    backgroundColor: active ? semantic.colors.textInverse : "transparent",
                    paddingHorizontal: spacing.mdg,
                    paddingVertical: spacing.sm,
                  }}
                >
                  <Text variant="caption" numberOfLines={1} style={{ fontWeight: "700", color: active ? semantic.colors.brand : semantic.colors.textInverse }}>
                    {t.name}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        ) : undefined
      }
    />
  );
}
