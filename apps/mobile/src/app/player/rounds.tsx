import React, { useEffect, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Flag, MapPin } from "lucide-react-native";
import { Chip, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Round } from "@tyb/schema";
import { client } from "../../lib/client";
import { dayOfMonth, monthShort } from "../../features/player/home-data";
import { openRoundInLiveScoring } from "../../lib/watch-relay";
import { holeTypeLabel, roundDisplayName, roundTypeLabel } from "../../lib/labels";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { qk, useMyRounds, useRefetchStaleOnFocus } from "../../lib/queries";

function chipTone(round: Round): "paid" | "danger" | "accent" {
  if (round.settings && (round.settings as { status?: string }).status === "cancelled") return "danger";
  return round.is_complete ? "paid" : "accent";
}

export default function RoundsScreen() {
  const query = useMyRounds();
  useRefetchStaleOnFocus(qk.myRounds);
  const items = query.data ?? [];
  const loading = query.isPending;
  // A failed refresh keeps whatever was already listed; it only becomes an
  // error state (with Retry) when there's nothing to show.
  const error = query.isError && !query.data ? loadErrorMessage(query.error) : null;
  const load = () => query.refetch();

  const sorted = [...items].sort((a, b) => (b.start_date ?? "").localeCompare(a.start_date ?? ""));

  return (
    <Screen scroll={false}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>My rounds</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView
        contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.mdg }}
        refreshControl={<RefreshControl refreshing={query.isRefetching} onRefresh={() => void load()} />}
      >
        {loading ? (
          <Text variant="body" tone="textMuted">Loading rounds…</Text>
        ) : error && sorted.length === 0 ? (
          <ErrorState
            title="Couldn't load your rounds"
            message={error}
            onRetry={() => void load()}
          />
        ) : sorted.length === 0 ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <Flag size={24} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text variant="body" tone="textMuted">No rounds yet</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/player/play-setup")}>
              <Text variant="body" tone="brandStrong" style={{ fontWeight: "700" }}>Start your first round →</Text>
            </Pressable>
          </View>
        ) : (
          sorted.map((r) => {
            // The list endpoint sends `player_count`, not the participant rows.
            const players = r.player_count ?? r.participants?.length ?? 0;
            return (
              <Pressable
                key={r.id}
                accessibilityRole="button"
                onPress={() =>
                  r.is_complete
                    ? router.push({ pathname: "/player/round-detail", params: { id: r.id } })
                    : void openRoundInLiveScoring(r.id)
                }
                style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                  <View style={{ width: 44, borderRadius: radius.lg, backgroundColor: semantic.colors.surfaceMuted, paddingVertical: spacing.smd, alignItems: "center" }}>
                    <Text font="display" style={{ fontSize: 14, fontWeight: "800", color: semantic.colors.text }}>
                      {r.start_date ? dayOfMonth(r.start_date) : "--"}
                    </Text>
                    <Text variant="meta" style={{ color: semantic.colors.textMuted }}>
                      {r.start_date ? monthShort(r.start_date) : ""}
                    </Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                      <MapPin size={13} strokeWidth={2.4} color={semantic.colors.textMuted} />
                      <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{roundDisplayName(r.name)}</Text>
                    </View>
                    <Text variant="caption" tone="textMuted">
                      {roundTypeLabel(r.type)} · {holeTypeLabel(r.hole_type, r.hole_count)} · {players} player{players === 1 ? "" : "s"}
                    </Text>
                  </View>
                  <Chip tone={chipTone(r)} label={r.is_complete ? "Completed" : "In progress"} />
                </View>
              </Pressable>
            );
          })
        )}
      </ScrollView>
    </Screen>
  );
}
