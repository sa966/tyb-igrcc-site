import React, { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Bell, CheckCheck, ChevronLeft, Settings2 } from "lucide-react-native";
import { dialog, IconButton, Pressable, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { AppNotification, NotificationCategoryKey } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { CATEGORIES, categoryOf } from "../../features/notifications/categories";
import { DATE_GROUPS, dateGroup, relativeTime } from "../../features/notifications/format";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

type Filter = "all" | NotificationCategoryKey;

/** Inbox filter chips — account notices only show under "All". */
const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  ...CATEGORIES.filter((c) => c.key !== "account").map((c) => ({ key: c.key as Filter, label: c.label })),
];

const EMPTY_COPY: Record<Filter, string> = {
  all: "Bookings, round invites, scores and club news show here.",
  bookings: "Tee-time confirmations, payment receipts and booking reminders.",
  rounds: "Round invitations and live score updates from your group.",
  tournaments: "Registration updates and live leaderboards for events you're in.",
  club_news: "Announcements from the clubhouse.",
  achievements: "Milestones you unlock on the course.",
  account: "Membership and wallet updates.",
};

export default function NotificationsScreen() {
  const [items, setItems] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(async () => {
    try {
      const list = await client().getNotifications();
      setItems(Array.isArray(list) ? list : []);
    } catch {
      // Keep what's on screen; an empty first load shows the empty state.
    } finally {
      setLoading(false);
    }
  }, []);

  // Refetch on focus so reads made on the detail page show when coming back.
  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  const filtered = useMemo(
    () => (filter === "all" ? items : items.filter((n) => categoryOf(n).key === filter)),
    [items, filter],
  );
  const groups = useMemo(() => {
    const by = new Map<string, AppNotification[]>();
    for (const n of filtered) {
      const g = dateGroup(n.created_at);
      by.set(g, [...(by.get(g) ?? []), n]);
    }
    return DATE_GROUPS.filter((g) => by.has(g)).map((g) => ({ label: g, items: by.get(g)! }));
  }, [filtered]);
  const unreadCount = items.filter((n) => !n.is_read).length;
  const unreadByCategory = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of items) if (!n.is_read) counts.set(categoryOf(n).key, (counts.get(categoryOf(n).key) ?? 0) + 1);
    return counts;
  }, [items]);

  async function markAllRead() {
    const before = items;
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true, read_at: n.read_at ?? new Date().toISOString() })));
    try {
      await client().markAllNotificationsRead();
    } catch (e) {
      setItems(before);
      dialog.alert("Couldn't mark all as read", describeError(e), undefined, { tone: "danger" });
    }
  }

  function open(n: AppNotification) {
    if (!n.is_read) {
      setItems((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)));
      client().markNotificationRead(n.id).catch(() => {});
    }
    router.push(`/player/notification-detail?id=${encodeURIComponent(n.id)}` as never);
  }

  return (
    <Screen scroll={false} statusBar="dark">
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          <IconButton icon={ChevronLeft} label="Back" onPress={() => (router.canGoBack() ? router.back() : router.replace("/player"))} background={semantic.colors.surface} style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }} />
          <View style={{ flex: 1 }}>
            <Text variant="display" style={{ fontSize: 22, color: semantic.colors.text }}>Notifications</Text>
            <Text variant="caption" tone="textMuted">{unreadCount > 0 ? `${unreadCount} unread` : "You're all caught up"}</Text>
          </View>
          <IconButton
            icon={CheckCheck}
            label="Mark all as read"
            disabled={unreadCount === 0}
            onPress={() => void markAllRead()}
            background={semantic.colors.surface}
            color={unreadCount > 0 ? semantic.colors.brand : semantic.colors.textMuted}
            style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }}
          />
          <IconButton icon={Settings2} label="Notification settings" onPress={() => router.push("/player/settings")} background={semantic.colors.surface} style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }} />
        </View>
      </View>

      <View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd, paddingHorizontal: spacing.xl, paddingVertical: spacing.lgx }}>
          {FILTERS.map((f) => {
            const active = filter === f.key;
            const count = f.key === "all" ? unreadCount : unreadByCategory.get(f.key) ?? 0;
            return (
              <Pressable
                key={f.key}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                onPress={() => setFilter(f.key)}
                style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs, borderRadius: radius.full, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : semantic.colors.surface, paddingHorizontal: spacing.lg, paddingVertical: spacing.smd }}
              >
                <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>{f.label}</Text>
                {count > 0 ? (
                  <View style={{ minWidth: 18, height: 18, borderRadius: 9, paddingHorizontal: 5, alignItems: "center", justifyContent: "center", backgroundColor: active ? semantic.colors.textInverse : semantic.colors.brandSoft }}>
                    <Text variant="caption" style={{ fontSize: 10, fontWeight: "800", color: semantic.colors.brand }}>{count}</Text>
                  </View>
                ) : null}
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingBottom: spacing.xl5, flexGrow: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void onRefresh()} tintColor={semantic.colors.brand} />}
      >
        {loading ? (
          <View style={{ paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
            {[0, 1, 2].map((i) => (
              <View key={i} style={{ height: 76, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, opacity: 0.7 - i * 0.15 }} />
            ))}
          </View>
        ) : filtered.length === 0 ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingTop: spacing.xl5 * 2, paddingHorizontal: spacing.xl5 }}>
            <View style={{ width: 64, height: 64, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <Bell size={28} strokeWidth={2} color={semantic.colors.brand} />
            </View>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
              {filter === "all" ? "No notifications yet" : `No ${FILTERS.find((f) => f.key === filter)?.label.toLowerCase()} yet`}
            </Text>
            <Text variant="caption" tone="textMuted" style={{ textAlign: "center", lineHeight: 18 }}>{EMPTY_COPY[filter]}</Text>
          </View>
        ) : (
          groups.map((group) => (
            <View key={group.label}>
              <Text variant="caption" tone="textMuted" style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.smd, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 }}>
                {group.label}
              </Text>
              <View style={{ marginHorizontal: spacing.xl, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
                {group.items.map((n, i) => {
                  const cat = categoryOf(n);
                  const Icon = cat.icon;
                  const unread = !n.is_read;
                  return (
                    <Pressable
                      key={n.id}
                      accessibilityRole="button"
                      accessibilityLabel={`${unread ? "Unread. " : ""}${n.title}. ${n.message}`}
                      onPress={() => open(n)}
                      pressScale={0.985}
                      style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.lg, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight, backgroundColor: unread ? semantic.colors.surface : semantic.colors.surface }}
                    >
                      <View style={{ width: 40, height: 40, borderRadius: radius.lg, backgroundColor: cat.soft, alignItems: "center", justifyContent: "center" }}>
                        <Icon size={18} strokeWidth={2.3} color={cat.color} />
                      </View>
                      <View style={{ flex: 1, minWidth: 0 }}>
                        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
                          <Text variant="body" numberOfLines={1} style={{ flex: 1, fontWeight: unread ? "800" : "600", color: semantic.colors.text }}>{n.title}</Text>
                          <Text variant="caption" tone="textMuted" style={{ fontSize: 10.5 }}>{relativeTime(n.created_at)}</Text>
                        </View>
                        <Text variant="caption" numberOfLines={2} style={{ marginTop: 2, lineHeight: 17, color: unread ? semantic.colors.text : semantic.colors.textMuted }}>{n.message}</Text>
                        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, marginTop: spacing.smd }}>
                          <Text variant="caption" style={{ fontSize: 10.5, fontWeight: "700", color: cat.color }}>{cat.label}</Text>
                          {n.is_action_required ? (
                            <View style={{ borderRadius: radius.full, backgroundColor: semantic.colors.accentSoft, paddingHorizontal: spacing.smd, paddingVertical: 1 }}>
                              <Text variant="caption" style={{ fontSize: 10, fontWeight: "700", color: semantic.colors.accentStrong }}>Action needed</Text>
                            </View>
                          ) : null}
                        </View>
                      </View>
                      {unread ? <View accessibilityElementsHidden style={{ width: 8, height: 8, borderRadius: 4, marginTop: 6, backgroundColor: cat.color }} /> : null}
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ))
        )}
      </ScrollView>
    </Screen>
  );
}
