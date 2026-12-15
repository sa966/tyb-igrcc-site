import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Platform, RefreshControl, ScrollView, Share, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { Share2 } from "lucide-react-native";
import { Pressable, Screen, Text, BackButton } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { RoundScorecard } from "@tyb/schema";
import { client } from "../../lib/client";
import { roundDisplayName } from "../../lib/labels";
import { COURSE_NAME, ScorecardCard, cardDate, playerName, scorecardHoleNumbers, shareScorecard } from "../../features/round/ScorecardCard";
import { roundFollowUrl } from "../../features/leaderboard/share";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export default function RoundDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [card, setCard] = useState<RoundScorecard | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const stableford = card?.scoring_format === "stableford";

  const holeNumbers = useMemo(() => (card ? scorecardHoleNumbers(card) : []), [card]);
  const ranked = useMemo(
    () =>
      (card?.participants ?? [])
        .slice()
        // Stableford: most points first; stroke play: lowest net.
        .sort((a, b) => (stableford ? (b.stableford_total ?? 0) - (a.stableford_total ?? 0) : a.net - b.net)),
    [card, stableford],
  );

  async function share() {
    if (!card || !id) return;
    const lines = ranked.map((p) =>
      stableford ? `${playerName(p)}: ${p.stableford_total ?? 0} pts (${p.gross} gross)` : `${playerName(p)}: ${p.gross} gross / ${p.net} net`,
    );
    const title = `${roundDisplayName(card.competition)} · ${cardDate(card.date)}`;
    const message = `${title}\n${COURSE_NAME}\n\n${lines.join("\n")}`;
    const url = roundFollowUrl(id);
    try {
      // iOS shows `url` as a rich link; Android ignores it, so it goes in the text there.
      await Share.share(Platform.OS === "ios" ? { title, message, url } : { title, message: `${message}\n\n${url}` });
    } catch {
      // Share sheet dismissed / unavailable — nothing to do.
    }
  }

  // A failed refresh keeps the scorecard already shown.
  const load = useCallback(() => {
    if (!id) return Promise.resolve();
    return client()
      .getRoundScorecard(id)
      .then(setCard)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [id]);
  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  return (
    <Screen scroll={false}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/rounds"))} />
          <Text variant="label" style={{ color: semantic.colors.text }}>Scorecard</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Share scorecard"
            disabled={!card}
            onPress={() => void share()}
            style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center", opacity: card ? 1 : 0.4 }}
          >
            <Share2 size={16} strokeWidth={2.6} color={semantic.colors.text} />
          </Pressable>
        </View>
      </View>

      <ScrollView
        contentContainerStyle={{ paddingHorizontal: spacing.md, paddingTop: spacing.xl, paddingBottom: spacing.xl5, gap: spacing.lgx }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            tintColor={semantic.colors.brand}
            onRefresh={() => {
              setRefreshing(true);
              void load().finally(() => setRefreshing(false));
            }}
          />
        }
      >
        {loading ? (
          <Text variant="body" tone="textMuted">Loading scorecard…</Text>
        ) : !card ? (
          <Text variant="body" tone="textMuted">{"Couldn't load this round's scorecard."}</Text>
        ) : (
          ranked.map((p) => <ScorecardCard key={p.account_id} card={card} player={p} holeNumbers={holeNumbers} onShare={() => void shareScorecard(card, p, id)} />)
        )}
      </ScrollView>
    </Screen>
  );
}
