import React, { useCallback, useEffect, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { ChevronLeft, Megaphone } from "lucide-react-native";
import { IconButton, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews } from "@tyb/schema";
import { client } from "../../lib/client";
import { NewsCard, NewsCardSkeleton } from "../../features/news/news-card";
import { sortNews } from "../../features/news/format";
import { Entrance } from "../../features/news/entrance";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export default function ClubNewsScreen() {
  const [items, setItems] = useState<ClubNews[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    try {
      const list = await client().getClubNews(1, 30);
      setItems(sortNews(Array.isArray(list) ? list : []));
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }, []);

  // On every focus: an RSVP on the news detail changes the "Going" pills here.
  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  return (
    <Screen scroll={false} statusBar="dark">
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <IconButton icon={ChevronLeft} label="Back" onPress={() => (router.canGoBack() ? router.back() : router.replace("/player"))} background={semantic.colors.surface} style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }} />
        <Text variant="display" accessibilityRole="header" style={{ fontSize: 22, color: semantic.colors.text }}>Club news</Text>
      </View>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ padding: spacing.xl, gap: spacing.lgx, flexGrow: 1 }}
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
          [0, 1, 2].map((i) => <NewsCardSkeleton key={i} index={i} />)
        ) : items.length === 0 ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingTop: spacing.xl5 * 2 }}>
            <View style={{ width: 64, height: 64, borderRadius: radius.full, backgroundColor: semantic.colors.accentSoft, alignItems: "center", justifyContent: "center" }}>
              <Megaphone size={28} strokeWidth={2} color={semantic.colors.accentStrong} />
            </View>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{failed ? "Couldn't load club news" : "No news yet"}</Text>
            <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
              {failed ? "Pull down to try again." : "Announcements, events and offers from the clubhouse will appear here."}
            </Text>
          </View>
        ) : (
          items.map((item, i) => (
            <Entrance key={item.id} index={i}>
              <NewsCard item={item} />
            </Entrance>
          ))
        )}
      </ScrollView>
    </Screen>
  );
}
