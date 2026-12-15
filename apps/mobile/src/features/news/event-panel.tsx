import React, { useState } from "react";
import { Linking, Share, View } from "react-native";
import { CalendarClock, CalendarPlus, CalendarX, Check, MapPin, Users } from "lucide-react-native";
import { Avatar, Button, dialog, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews, ClubNewsRsvpSummary } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { eventShareText, eventWhen, googleCalendarUrl, isEventCancelled, isEventOver } from "./format";
import { newsShareContent } from "./share";
import { DateBadge } from "./news-card";

function Row({ icon: Icon, children }: { icon: typeof MapPin; children: React.ReactNode }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.md }}>
      <Icon size={16} strokeWidth={2.3} color={semantic.colors.brand} style={{ marginTop: 2 }} />
      <View style={{ flex: 1 }}>{children}</View>
    </View>
  );
}

function capacityLine(rsvp: ClubNewsRsvpSummary): string {
  const going = `${rsvp.going_count} going`;
  if (rsvp.capacity == null) return going;
  if (rsvp.is_full) return `${going} · Full`;
  const left = rsvp.spots_left ?? Math.max(0, rsvp.capacity - rsvp.going_count);
  return `${going} · ${left} ${left === 1 ? "spot" : "spots"} left`;
}

/** Optimistic flip of the summary before the server answers. */
function optimistic(rsvp: ClubNewsRsvpSummary, going: boolean): ClubNewsRsvpSummary {
  const going_count = Math.max(0, rsvp.going_count + (going ? 1 : -1));
  const spots_left = rsvp.capacity != null ? Math.max(0, rsvp.capacity - going_count) : rsvp.spots_left;
  return {
    ...rsvp,
    is_going: going,
    going_count,
    spots_left,
    is_full: rsvp.capacity != null ? going_count >= rsvp.capacity : false,
  };
}

async function addToCalendar(item: ClubNews) {
  const gcal = googleCalendarUrl(item);
  dialog.alert(
    "Add to calendar",
    "Add it to Google Calendar or share it.",
    [
      ...(gcal
        ? [{ text: "Google Calendar", onPress: () => void Linking.openURL(gcal).catch(() => dialog.alert("Couldn't open Google Calendar")) }]
        : []),
      { text: "Share details", onPress: () => void Share.share(newsShareContent(item, eventShareText(item))).catch(() => {}) },
      { text: "Cancel", style: "cancel" },
    ],
    { tone: "info" },
  );
}

/** When/where, RSVP, attendees and add-to-calendar for an event post. */
export function EventPanel({ item, onRsvpChange }: { item: ClubNews; onRsvpChange: (rsvp: ClubNewsRsvpSummary) => void }) {
  const [busy, setBusy] = useState(false);
  const rsvp = item.rsvp;
  const cancelled = isEventCancelled(item);
  const over = isEventOver(item);

  const toggle = async () => {
    if (!rsvp || busy) return;
    const goingNext = !rsvp.is_going;
    if (!goingNext) {
      const ok = await dialog.confirm({ title: "Not going any more?", message: "Your spot will be released for someone else.", confirmText: "Cancel RSVP", cancelText: "Keep my spot", destructive: true });
      if (!ok) return;
    }
    const previous = rsvp;
    onRsvpChange(optimistic(rsvp, goingNext));
    setBusy(true);
    try {
      const fresh = goingNext ? await client().rsvpClubNewsEvent(item.id) : await client().cancelClubNewsRsvp(item.id);
      if (fresh && typeof fresh === "object") onRsvpChange(fresh);
    } catch (e) {
      onRsvpChange(previous);
      dialog.alert(goingNext ? "Couldn't save your RSVP" : "Couldn't cancel your RSVP", describeError(e), undefined, { tone: "danger" });
    } finally {
      setBusy(false);
    }
  };

  const attendees = rsvp?.attendees ?? [];
  const canRsvp = Boolean(rsvp && rsvp.is_open && !cancelled);

  return (
    <View style={{ gap: spacing.lgx }}>
      {cancelled ? (
        <View accessibilityRole="alert" style={{ flexDirection: "row", gap: spacing.md, borderRadius: radius.lg, backgroundColor: semantic.colors.dangerSoft, padding: spacing.lgx, alignItems: "flex-start" }}>
          <CalendarX size={18} strokeWidth={2.3} color={semantic.colors.danger} />
          <View style={{ flex: 1, gap: 2 }}>
            <Text variant="bodyStrong" style={{ color: semantic.colors.danger }}>This event has been cancelled</Text>
            {item.event_cancel_reason ? <Text variant="caption" style={{ color: semantic.colors.text }}>{item.event_cancel_reason}</Text> : null}
          </View>
        </View>
      ) : null}

      <View style={{ flexDirection: "row", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
        <DateBadge iso={item.event_start} size={56} />
        <View style={{ flex: 1, gap: spacing.md }}>
          <Row icon={CalendarClock}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textDecorationLine: cancelled ? "line-through" : "none" }}>
              {eventWhen(item.event_start, item.event_end)}
            </Text>
            <Text variant="caption" tone="textMuted">Lagos time</Text>
          </Row>
          {item.location ? (
            <Row icon={MapPin}>
              <Text variant="body" style={{ color: semantic.colors.text }}>{item.location}</Text>
            </Row>
          ) : null}
          {rsvp ? (
            <Row icon={Users}>
              <Text variant="body" style={{ color: rsvp.is_full && !rsvp.is_going ? semantic.colors.danger : semantic.colors.text }} accessibilityLiveRegion="polite">
                {capacityLine(rsvp)}
              </Text>
            </Row>
          ) : null}
        </View>
      </View>

      {rsvp && !cancelled ? (
        rsvp.is_going ? (
          <View style={{ flexDirection: "row", gap: spacing.md, alignItems: "center" }}>
            <View style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.md, borderRadius: radius.xl, backgroundColor: semantic.colors.brandSoft, paddingVertical: spacing.lg, paddingHorizontal: spacing.lgx }}>
              <View style={{ width: 22, height: 22, borderRadius: radius.full, backgroundColor: semantic.colors.brand, alignItems: "center", justifyContent: "center" }}>
                <Check size={13} strokeWidth={3} color={semantic.colors.textInverse} />
              </View>
              <Text variant="bodyStrong" style={{ color: semantic.colors.brand }}>You&apos;re going</Text>
            </View>
            {canRsvp ? <Button tone="ghost" label="Can't go" onPress={() => void toggle()} disabled={busy} accessibilityHint="Cancels your RSVP" /> : null}
          </View>
        ) : canRsvp && !rsvp.is_full ? (
          <Button tone="brand" size="lg" label="I'm going" icon={Check} loading={busy} onPress={() => void toggle()} accessibilityHint="Reserves your spot at this event" />
        ) : (
          <View style={{ borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, padding: spacing.lg, alignItems: "center" }}>
            <Text variant="bodyStrong" tone="textMuted">{rsvp.is_full ? "This event is full" : over ? "This event has finished" : "RSVPs are closed"}</Text>
          </View>
        )
      ) : null}

      {attendees.length > 0 ? (
        <View style={{ gap: spacing.md }}>
          <Text variant="label" style={{ fontSize: 15, color: semantic.colors.text }}>Who&apos;s going</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.lg }}>
            {attendees.slice(0, 18).map((a, i) => (
              <View key={`${a.first_name}-${i}`} style={{ alignItems: "center", gap: 4, width: 52 }}>
                <Avatar name={a.first_name} source={a.avatar_url ?? null} size={40} />
                <Text variant="caption" numberOfLines={1} style={{ color: semantic.colors.text, fontSize: 11 }}>{a.first_name}</Text>
              </View>
            ))}
            {rsvp && rsvp.going_count > attendees.slice(0, 18).length ? (
              <View style={{ alignItems: "center", gap: 4, width: 52 }}>
                <View style={{ width: 40, height: 40, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                  <Text variant="caption" style={{ fontWeight: "800", color: semantic.colors.textMuted }}>+{rsvp.going_count - attendees.slice(0, 18).length}</Text>
                </View>
              </View>
            ) : null}
          </View>
        </View>
      ) : null}

      {!cancelled && !over && item.event_start ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Add this event to your calendar"
          onPress={() => void addToCalendar(item)}
          style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.md, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.border, paddingVertical: spacing.lg }}
        >
          <CalendarPlus size={16} strokeWidth={2.3} color={semantic.colors.brand} />
          <Text variant="bodyStrong" style={{ color: semantic.colors.brand }}>Add to calendar</Text>
        </Pressable>
      ) : null}
    </View>
  );
}
