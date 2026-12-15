import React from "react";
import { ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Bell, CalendarClock, Minus, Plus, Trash2 } from "lucide-react-native";
import { IconButton, Pressable, Switch, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useNotificationPrefs } from "../../lib/prefs";
import { registerForPushNotifications, unregisterDevicePush } from "../../lib/notifications";
import { bookRoute } from "../../lib/notification-routes";
import { categoryMeta } from "./categories";
import { absoluteTime } from "./format";
import { useBookingReminders, useNotificationPreferences } from "./use-preferences";

const NUDGE_TIMES = ["07:00", "08:00", "12:00", "17:00", "19:00"];

function shiftTime(hhmm: string, minutes: number): string {
  const [h, m] = hhmm.split(":").map((x) => Number(x) || 0);
  const total = (((h * 60 + m + minutes) % 1440) + 1440) % 1440;
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

function formatClock(hhmm: string): string {
  const [h, m] = hhmm.split(":").map((x) => Number(x) || 0);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

const card = {
  borderRadius: radius.xl,
  borderWidth: 1,
  borderColor: semantic.colors.borderLight,
  backgroundColor: semantic.colors.surface,
  overflow: "hidden" as const,
};

/** Settings → Notifications: device push, per-category delivery, the daily
 *  booking nudge, and pending "remind me to book" reminders. */
export function NotificationSettingsSection() {
  const { prefs: device, setPref } = useNotificationPrefs();
  const pushOn = device.push ?? true;
  const { prefs, unavailable, setCategory, setNudge } = useNotificationPreferences();
  const { reminders, remove } = useBookingReminders();
  const nudge = prefs.booking_nudge;

  return (
    <View style={{ gap: spacing.mdg }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
        <Bell size={14} strokeWidth={2.4} color={semantic.colors.brand} />
        <Text variant="label" style={{ color: semantic.colors.text }}>Notifications</Text>
      </View>

      <View style={card}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx }}>
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Push notifications</Text>
            <Text variant="caption" tone="textMuted">{"Alerts on this phone, even when the app is closed"}</Text>
          </View>
          <Switch
            accessibilityLabel="Push notifications on this phone"
            value={pushOn}
            onValueChange={async (v) => {
              setPref("push", v);
              if (v) await registerForPushNotifications().catch(() => {});
              else await unregisterDevicePush().catch(() => {});
            }}
          />
        </View>
      </View>

      {unavailable ? (
        <Text variant="caption" tone="textMuted">{"Notification preferences can't be loaded right now — changes may not save."}</Text>
      ) : null}

      <View style={card}>
        <View style={{ flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.lgx, paddingTop: spacing.lg, paddingBottom: spacing.smd }}>
          <Text variant="caption" tone="textMuted" style={{ flex: 1, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 }}>Send me</Text>
          <Text variant="caption" tone="textMuted" style={{ width: 58, textAlign: "center", fontWeight: "700" }}>Push</Text>
          <Text variant="caption" tone="textMuted" style={{ width: 58, textAlign: "center", fontWeight: "700" }}>In app</Text>
        </View>
        {prefs.categories.map((c) => {
          const meta = categoryMeta(c.key);
          const Icon = meta?.icon;
          return (
            <View key={c.key} style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
              {Icon ? (
                <View style={{ width: 30, height: 30, borderRadius: radius.md, backgroundColor: meta.soft, alignItems: "center", justifyContent: "center" }}>
                  <Icon size={15} strokeWidth={2.3} color={meta.color} />
                </View>
              ) : null}
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{c.label}</Text>
                {c.description || c.locked ? (
                  <Text variant="caption" tone="textMuted" numberOfLines={2}>
                    {c.locked ? "Always on — important account notices" : c.description}
                  </Text>
                ) : null}
              </View>
              <View style={{ width: 58, alignItems: "center" }}>
                <Switch size="sm" accessibilityLabel={`${c.label} push notifications`} value={c.push && pushOn} disabled={!pushOn || c.locked} onValueChange={(v) => setCategory(c.key, "push", v)} />
              </View>
              <View style={{ width: 58, alignItems: "center" }}>
                <Switch size="sm" accessibilityLabel={`${c.label} in the app`} value={c.in_app} disabled={c.locked} onValueChange={(v) => setCategory(c.key, "in_app", v)} />
              </View>
            </View>
          );
        })}
      </View>

      <View style={card}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx }}>
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Daily nudge to book</Text>
            <Text variant="caption" tone="textMuted">{"A friendly reminder when you've nothing booked"}</Text>
          </View>
          <Switch accessibilityLabel="Daily nudge to book" value={nudge.enabled} onValueChange={(v) => setNudge({ enabled: v })} />
        </View>
        {nudge.enabled ? (
          <View style={{ paddingHorizontal: spacing.lgx, paddingBottom: spacing.lgx, gap: spacing.mdg }}>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd }}>
              {NUDGE_TIMES.map((t) => {
                const active = nudge.time === t;
                return (
                  <Pressable
                    key={t}
                    accessibilityRole="button"
                    accessibilityState={{ selected: active }}
                    onPress={() => setNudge({ time: t })}
                    style={{ borderRadius: radius.full, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : semantic.colors.surface, paddingHorizontal: spacing.lg, paddingVertical: spacing.smd }}
                  >
                    <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>{formatClock(t)}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
              <Text variant="caption" tone="textMuted" style={{ flex: 1 }}>Or fine-tune</Text>
              <IconButton icon={Minus} label="30 minutes earlier" onPress={() => setNudge({ time: shiftTime(nudge.time, -30) })} />
              <Text font="display" style={{ minWidth: 56, textAlign: "center", fontSize: 16, fontWeight: "800", color: semantic.colors.text }}>{formatClock(nudge.time)}</Text>
              <IconButton icon={Plus} label="30 minutes later" onPress={() => setNudge({ time: shiftTime(nudge.time, 30) })} />
            </View>
          </View>
        ) : null}
      </View>

      <View style={card}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, padding: spacing.lgx }}>
          <CalendarClock size={15} strokeWidth={2.4} color={semantic.colors.brand} />
          <Text variant="body" style={{ flex: 1, fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Booking reminders</Text>
          <Pressable accessibilityRole="button" hitSlop={8} onPress={() => router.push(bookRoute() as never)}>
            <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.brand }}>Add</Text>
          </Pressable>
        </View>
        {reminders.length === 0 ? (
          <Text variant="caption" tone="textMuted" style={{ paddingHorizontal: spacing.lgx, paddingBottom: spacing.lgx }}>
            {'None set. Use "Remind me to book" on the Book screen.'}
          </Text>
        ) : (
          reminders.map((r) => (
            <View key={r.id} style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingHorizontal: spacing.lgx, paddingVertical: spacing.mdg, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{absoluteTime(r.remind_at)}</Text>
                <Text variant="caption" tone="textMuted" numberOfLines={1}>
                  {r.target_date ? `To book ${new Date(`${r.target_date}T00:00:00`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "short" })}` : "To book a round"}
                  {r.note ? ` · ${r.note}` : ""}
                </Text>
              </View>
              <IconButton icon={Trash2} label="Delete reminder" color={semantic.colors.danger} onPress={() => void remove(r.id)} />
            </View>
          ))
        )}
      </View>
    </View>
  );
}
