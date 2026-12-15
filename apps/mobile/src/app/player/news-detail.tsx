import React, { useCallback, useEffect, useState } from "react";
import { Image, RefreshControl, ScrollView, Share, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronLeft, Pin, Share2, Tag, TriangleAlert, Trophy } from "lucide-react-native";
import { IconButton, Pressable, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews, ClubNewsRsvpSummary } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { eventShareText, isOfferEnded, newsDate, postType, typeLabel } from "../../features/news/format";
import { RichText } from "../../features/news/rich-text";
import { newsShareContent } from "../../features/news/share";
import { GalleryStrip, GalleryViewer } from "../../features/news/gallery";
import { EventPanel } from "../../features/news/event-panel";
import { NewsCta } from "../../features/news/cta";
import { Entrance } from "../../features/news/entrance";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export default function ClubNewsDetailScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [item, setItem] = useState<ClubNews | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [heroOpen, setHeroOpen] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const n = await client().getClubNewsItem(id);
      setItem(n);
      setError(null);
    } catch (e) {
      setError(describeError(e));
    }
  }, [id]);

  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  const share = () => {
    if (!item) return;
    const text = postType(item) === "event" ? eventShareText(item) : [item.title, item.summary, "— TYB Golf club news"].filter(Boolean).join("\n\n");
    Share.share(newsShareContent(item, text)).catch(() => {});
  };

  const setRsvp = (rsvp: ClubNewsRsvpSummary) => setItem((prev) => (prev ? { ...prev, rsvp } : prev));

  const type = item ? postType(item) : "announcement";
  const urgent = Boolean(item?.is_urgent);
  const gallery = item?.gallery ?? [];

  return (
    <Screen scroll={false} statusBar="dark">
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.sm }}>
        <IconButton icon={ChevronLeft} label="Back" onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/news" as never))} background={semantic.colors.surface} style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }} />
        <IconButton icon={Share2} label="Share" disabled={!item} onPress={share} background={semantic.colors.surface} style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }} />
      </View>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingBottom: spacing.xl9 }}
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
        {error && !item ? (
          <View style={{ padding: spacing.xl, gap: spacing.smd }}>
            <Text variant="heading" style={{ color: semantic.colors.text }}>Story unavailable</Text>
            <Text variant="body" tone="textMuted">{error}</Text>
          </View>
        ) : !item ? (
          <View style={{ padding: spacing.xl, gap: spacing.mdg }}>
            <View style={{ aspectRatio: 16 / 9, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted }} />
            <View style={{ height: 28, width: "80%", borderRadius: radius.md, backgroundColor: semantic.colors.surfaceMuted }} />
            <View style={{ height: 16, width: "60%", borderRadius: radius.md, backgroundColor: semantic.colors.surfaceMuted }} />
          </View>
        ) : (
          <View style={{ padding: spacing.xl, gap: spacing.lgx }}>
            {item.image_url ? (
              <Entrance>
                <Pressable accessibilityRole="imagebutton" accessibilityLabel="View cover photo full screen" onPress={() => setHeroOpen(true)}>
                  <Image source={{ uri: item.image_url }} accessibilityIgnoresInvertColors resizeMode="cover" style={{ width: "100%", aspectRatio: 16 / 9, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted }} />
                </Pressable>
                <GalleryViewer images={[{ url: item.image_url }]} index={heroOpen ? 0 : null} onClose={() => setHeroOpen(false)} />
              </Entrance>
            ) : null}

            {urgent ? (
              <View accessibilityRole="alert" style={{ flexDirection: "row", alignItems: "center", gap: spacing.md, borderRadius: radius.lg, backgroundColor: semantic.colors.dangerSoft, paddingVertical: spacing.md, paddingHorizontal: spacing.lg }}>
                <TriangleAlert size={16} strokeWidth={2.4} color={semantic.colors.danger} />
                <Text variant="bodyStrong" style={{ color: semantic.colors.danger, flex: 1 }}>Urgent club notice</Text>
              </View>
            ) : null}

            <Entrance index={1} style={{ gap: spacing.md }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                {item.is_pinned ? <Pin size={12} strokeWidth={2.6} color={semantic.colors.accentStrong} /> : null}
                <Text variant="caption" style={{ fontWeight: "700", color: urgent ? semantic.colors.danger : semantic.colors.accentStrong, textTransform: "uppercase", letterSpacing: 0.6 }}>
                  {typeLabel(item)}{item.published_at ? ` · ${newsDate(item.published_at)}` : ""}
                </Text>
              </View>
              <Text variant="display" accessibilityRole="header" style={{ fontSize: 26, color: semantic.colors.text }}>{item.title}</Text>
              {item.summary ? <Text variant="body" style={{ fontSize: 16, lineHeight: 24, fontWeight: "600", color: semantic.colors.text }}>{item.summary}</Text> : null}
            </Entrance>

            {type === "tournament" && item.tournament_name ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.md, borderRadius: radius.lg, backgroundColor: semantic.colors.brandSoft, padding: spacing.lg }}>
                <Trophy size={16} strokeWidth={2.4} color={semantic.colors.brand} />
                <Text variant="bodyStrong" style={{ color: semantic.colors.brand, flex: 1 }}>{item.tournament_name}</Text>
              </View>
            ) : null}

            {type === "offer" && item.valid_until ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.md, borderRadius: radius.lg, backgroundColor: isOfferEnded(item) ? semantic.colors.surfaceMuted : semantic.colors.accentSoft, padding: spacing.lg }}>
                <Tag size={16} strokeWidth={2.4} color={isOfferEnded(item) ? semantic.colors.textMuted : semantic.colors.accentInk} />
                <Text variant="bodyStrong" style={{ color: isOfferEnded(item) ? semantic.colors.textMuted : semantic.colors.accentInk, flex: 1 }}>
                  {isOfferEnded(item) ? `This offer ended on ${newsDate(item.valid_until)}` : `Valid until ${newsDate(item.valid_until)}`}
                </Text>
              </View>
            ) : null}

            {type === "event" ? (
              <Entrance index={2}>
                <EventPanel item={item} onRsvpChange={setRsvp} />
              </Entrance>
            ) : null}

            <Entrance index={3}>
              <RichText doc={item.body_doc} fallback={item.body} />
            </Entrance>

            {gallery.length > 0 ? <GalleryStrip images={gallery} /> : null}

            <NewsCta item={item} />
          </View>
        )}
      </ScrollView>
    </Screen>
  );
}
