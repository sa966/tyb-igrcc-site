import React, { useCallback, useEffect, useState } from "react";
import { Image, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronLeft, Clock } from "lucide-react-native";
import { Button, IconButton, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { AppNotification } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { categoryOf, parseNotificationData } from "../../features/notifications/categories";
import { detailTime } from "../../features/notifications/format";
import {
  destinationForNotificationType,
  openNotificationTarget,
  resolveActionUrl,
} from "../../lib/notification-routes";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** Button copy for the notification's main action, by where it leads. */
function actionLabel(n: AppNotification): string | null {
  const t = n.type;
  if (t === "booking_nudge" || t === "booking_reminder") return "Book a tee time";
  if (t === "club_news" || t === "broadcast") return "Read the story";
  if (t === "round_invitation") return "Open round";
  if (t.startsWith("tournament_")) return "View leaderboard";
  if (t.startsWith("tee_time") || t === "payment_confirmed") return "View booking";
  if (t === "achievement_unlocked") return "See achievement";
  const data = parseNotificationData(n.data);
  const hasTarget =
    resolveActionUrl(n.action_url) != null ||
    destinationForNotificationType(t) != null ||
    typeof data.round_id === "string" ||
    typeof data.tournament_id === "string";
  return hasTarget ? "Open" : null;
}

export default function NotificationDetailScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [n, setN] = useState<AppNotification | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);

  const load = useCallback(() => {
    if (!id) return Promise.resolve();
    return client()
      .getNotification(id)
      .then((item) => {
        setN(item);
        if (!item.is_read) client().markNotificationRead(item.id).catch(() => {});
      })
      .catch((e) => setError(describeError(e)));
  }, [id]);
  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  const cat = n ? categoryOf(n) : null;
  const Icon = cat?.icon;
  const label = n ? actionLabel(n) : null;

  async function act() {
    if (!n) return;
    setOpening(true);
    try {
      await openNotificationTarget({ type: n.type, data: parseNotificationData(n.data), action_url: n.action_url });
    } finally {
      setOpening(false);
    }
  }

  return (
    <Screen
      statusBar="dark"
      onRefresh={load}
      footer={
        label ? (
          <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
            <Button label={label} loading={opening} onPress={() => void act()} />
          </View>
        ) : undefined
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <IconButton
          icon={ChevronLeft}
          label="Back"
          onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/notifications"))}
          background={semantic.colors.surface}
          style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }}
        />
      </View>

      {error && !n ? (
        <View style={{ padding: spacing.xl, gap: spacing.mdg }}>
          <Text variant="heading" style={{ color: semantic.colors.text }}>Notification unavailable</Text>
          <Text variant="body" tone="textMuted">{error}</Text>
        </View>
      ) : !n || !cat || !Icon ? (
        <View style={{ padding: spacing.xl, gap: spacing.mdg }}>
          <View style={{ width: 56, height: 56, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted }} />
          <View style={{ height: 24, width: "70%", borderRadius: radius.md, backgroundColor: semantic.colors.surfaceMuted }} />
          <View style={{ height: 64, borderRadius: radius.md, backgroundColor: semantic.colors.surfaceMuted, opacity: 0.6 }} />
        </View>
      ) : (
        <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl, gap: spacing.lgx }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <View style={{ width: 52, height: 52, borderRadius: radius.xl, backgroundColor: cat.soft, alignItems: "center", justifyContent: "center" }}>
              <Icon size={24} strokeWidth={2.2} color={cat.color} />
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="caption" style={{ fontWeight: "800", color: cat.color, textTransform: "uppercase", letterSpacing: 0.6 }}>{cat.label}</Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs, marginTop: 2 }}>
                <Clock size={11} strokeWidth={2.4} color={semantic.colors.textMuted} />
                <Text variant="caption" tone="textMuted">{detailTime(n.created_at)}</Text>
              </View>
            </View>
          </View>

          <Text variant="display" accessibilityRole="header" style={{ fontSize: 24, color: semantic.colors.text }}>{n.title}</Text>

          {n.image_url ? (
            <Image
              source={{ uri: n.image_url }}
              accessibilityIgnoresInvertColors
              style={{ width: "100%", aspectRatio: 16 / 9, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted }}
              resizeMode="cover"
            />
          ) : null}

          <Text variant="body" style={{ fontSize: 15, lineHeight: 23, color: semantic.colors.text }}>{n.message}</Text>

          {n.is_action_required ? (
            <View style={{ borderRadius: radius.lg, backgroundColor: semantic.colors.accentSoft, padding: spacing.lgx }}>
              <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.accentStrong }}>This needs your attention.</Text>
            </View>
          ) : null}
        </View>
      )}
    </Screen>
  );
}
