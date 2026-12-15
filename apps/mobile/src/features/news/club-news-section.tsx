import React, { useCallback, useState } from "react";
import { View } from "react-native";
import { router, useFocusEffect } from "expo-router";
import { ChevronRight, Newspaper } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews } from "@tyb/schema";
import { client } from "../../lib/client";
import { NewsCard } from "./news-card";
import { sortNews } from "./format";

/** Home-screen "Club news": the top two stories (pinned first) and a link
 *  to the full list. Urgent posts already have the banner at the top of
 *  Home, so they're not repeated here. Always rendered, so "See all" stays
 *  reachable even when only urgent (or no) stories exist. */
export function ClubNewsSection() {
  const [items, setItems] = useState<ClubNews[]>([]);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      client()
        .getClubNews(1, 6)
        .then((list) => {
          if (cancelled) return;
          const all = sortNews(Array.isArray(list) ? list : []);
          setItems(all.filter((n) => !n.is_urgent).slice(0, 2));
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, []),
  );

  return (
    <View style={{ marginTop: spacing.xl3 }}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.mdg }}>
        <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Club news</Text>
        <Pressable accessibilityRole="link" accessibilityLabel="See all club news" hitSlop={8} onPress={() => router.push("/player/news" as never)} style={{ flexDirection: "row", alignItems: "center", gap: 2 }}>
          <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.brand }}>See all</Text>
          <ChevronRight size={13} strokeWidth={2.6} color={semantic.colors.brand} />
        </Pressable>
      </View>
      {items.length > 0 ? (
        <View style={{ gap: spacing.mdg }}>
          {items.map((item) => (
            <NewsCard key={item.id} item={item} compact />
          ))}
        </View>
      ) : (
        <Pressable
          accessibilityRole="link"
          accessibilityLabel="Open club news"
          onPress={() => router.push("/player/news" as never)}
          style={{ borderRadius: radius.xl, borderWidth: 1, borderStyle: "dashed", borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, flexDirection: "row", alignItems: "center", gap: spacing.lgx }}
        >
          <View style={{ width: 36, height: 36, borderRadius: radius.lg, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
            <Newspaper size={16} strokeWidth={2.4} color={semantic.colors.brand} />
          </View>
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Events and announcements</Text>
            <Text variant="caption" tone="textMuted">News, events and RSVPs from the club.</Text>
          </View>
          <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
        </Pressable>
      )}
    </View>
  );
}
