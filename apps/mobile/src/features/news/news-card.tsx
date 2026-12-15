import React from "react";
import { Image, View } from "react-native";
import { router } from "expo-router";
import { CalendarX, Construction, MapPin, Megaphone, Pin, Tag, TriangleAlert, Trophy, Users } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews } from "@tyb/schema";
import { newsRoute } from "../../lib/notification-routes";
import {
  dateBadge,
  eventWhen,
  isEventCancelled,
  isOfferEnded,
  newsDate,
  postType,
  sortNews,
  typeLabel,
} from "./format";

// Kept as exports here: older imports read them from news-card.
export { newsDate, sortNews };

/** Calendar-page style day/month badge for event posts. */
export function DateBadge({ iso, size = 52, overlay = false }: { iso?: string | null; size?: number; overlay?: boolean }) {
  const parts = dateBadge(iso);
  if (!parts) return null;
  return (
    <View
      style={{
        width: size,
        borderRadius: radius.lg,
        overflow: "hidden",
        backgroundColor: semantic.colors.surface,
        borderWidth: overlay ? 0 : 1,
        borderColor: semantic.colors.borderLight,
        alignItems: "center",
      }}
    >
      <View style={{ alignSelf: "stretch", backgroundColor: semantic.colors.brand, paddingVertical: 2, alignItems: "center" }}>
        <Text variant="caption" style={{ fontSize: 10, fontWeight: "800", color: semantic.colors.textInverse, letterSpacing: 0.8 }}>{parts.month}</Text>
      </View>
      <Text variant="display" style={{ fontSize: size * 0.42, color: semantic.colors.text, paddingVertical: 2 }}>{parts.day}</Text>
    </View>
  );
}

function Pill({ label, tone, icon: Icon }: { label: string; tone: "brand" | "accent" | "danger" | "muted"; icon?: typeof Users }) {
  const bg = { brand: semantic.colors.brandSoft, accent: semantic.colors.accentSoft, danger: semantic.colors.dangerSoft, muted: semantic.colors.surfaceMuted }[tone];
  const fg = { brand: semantic.colors.brand, accent: semantic.colors.accentInk, danger: semantic.colors.danger, muted: semantic.colors.textMuted }[tone];
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 4, borderRadius: radius.full, backgroundColor: bg, paddingHorizontal: spacing.md, paddingVertical: 3 }}>
      {Icon ? <Icon size={11} strokeWidth={2.6} color={fg} /> : null}
      <Text variant="caption" style={{ fontSize: 11, fontWeight: "700", color: fg }}>{label}</Text>
    </View>
  );
}

/** Type-specific footer line(s) for a card. */
function CardMeta({ item, compact }: { item: ClubNews; compact: boolean }) {
  const type = postType(item);
  if (type === "event") {
    const cancelled = isEventCancelled(item);
    const going = item.rsvp?.going_count ?? 0;
    return (
      <View style={{ gap: spacing.sm, marginTop: spacing.xs }}>
        {!compact && item.location ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
            <MapPin size={12} strokeWidth={2.4} color={semantic.colors.textMuted} />
            <Text variant="caption" tone="textMuted" numberOfLines={1} style={{ flex: 1 }}>{item.location}</Text>
          </View>
        ) : null}
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd }}>
          {cancelled ? (
            <Pill label="Cancelled" tone="danger" icon={CalendarX} />
          ) : (
            <>
              <Pill label={`Going · ${going}`} tone={item.rsvp?.is_going ? "brand" : "muted"} icon={Users} />
              {item.rsvp?.is_full ? <Pill label="Full" tone="danger" /> : null}
              {item.rsvp?.is_going ? <Pill label="You're going" tone="accent" /> : null}
            </>
          )}
        </View>
      </View>
    );
  }
  if (type === "offer" && item.valid_until) {
    const ended = isOfferEnded(item);
    return (
      <View style={{ flexDirection: "row", marginTop: spacing.xs }}>
        <Pill label={ended ? "Offer ended" : `Valid until ${newsDate(item.valid_until)}`} tone={ended ? "muted" : "accent"} icon={Tag} />
      </View>
    );
  }
  if (type === "tournament" && item.tournament_name) {
    return (
      <View style={{ flexDirection: "row", marginTop: spacing.xs }}>
        <Pill label={item.tournament_name} tone="brand" icon={Trophy} />
      </View>
    );
  }
  return null;
}

/** One club-news story; `compact` is the home-screen row. */
export function NewsCard({ item, compact = false }: { item: ClubNews; compact?: boolean }) {
  const type = postType(item);
  const urgent = Boolean(item.is_urgent);
  const highlight = type === "course_update" || urgent;
  const isEvent = type === "event";
  const date = isEvent ? eventWhen(item.event_start, null) : newsDate(item.published_at);
  const image = item.image_thumb_url || item.image_url;
  const borderColor = urgent ? semantic.colors.danger : highlight ? semantic.colors.accent : semantic.colors.borderLight;
  const eyebrowColor = urgent ? semantic.colors.danger : semantic.colors.accentStrong;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${urgent ? "Urgent. " : ""}${typeLabel(item)}: ${item.title}${date ? `, ${date}` : ""}`}
      onPress={() => router.push(newsRoute(item.id) as never)}
      style={{
        borderRadius: radius.xl,
        borderWidth: highlight ? 1.5 : 1,
        borderColor,
        backgroundColor: urgent ? semantic.colors.dangerSoft : semantic.colors.surface,
        overflow: "hidden",
        flexDirection: compact ? "row" : "column",
      }}
    >
      {image ? (
        <View style={compact ? { alignSelf: "stretch" } : undefined}>
          <Image
            source={{ uri: image }}
            accessibilityIgnoresInvertColors
            resizeMode="cover"
            style={compact ? { width: 84, flex: 1, minHeight: 84, backgroundColor: semantic.colors.surfaceMuted } : { width: "100%", aspectRatio: 16 / 9, backgroundColor: semantic.colors.surfaceMuted }}
          />
          {isEvent && !compact ? (
            <View style={{ position: "absolute", left: spacing.lg, top: spacing.lg }}>
              <DateBadge iso={item.event_start} overlay />
            </View>
          ) : null}
        </View>
      ) : isEvent ? (
        <View style={{ padding: compact ? spacing.lg : spacing.lgx, paddingBottom: compact ? spacing.lg : 0, paddingRight: compact ? 0 : spacing.lgx }}>
          <DateBadge iso={item.event_start} size={compact ? 48 : 52} />
        </View>
      ) : compact ? (
        <View style={{ width: 64, alignItems: "center", justifyContent: "center", backgroundColor: urgent ? semantic.colors.dangerSoft : semantic.colors.accentSoft }}>
          {highlight ? (
            urgent ? <TriangleAlert size={20} strokeWidth={2.2} color={semantic.colors.danger} /> : <Construction size={20} strokeWidth={2.2} color={semantic.colors.accentStrong} />
          ) : (
            <Megaphone size={20} strokeWidth={2.2} color={semantic.colors.accentStrong} />
          )}
        </View>
      ) : null}
      <View style={{ flex: 1, padding: spacing.lgx, gap: spacing.xs }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
          {item.is_pinned ? <Pin size={11} strokeWidth={2.6} color={semantic.colors.accentStrong} /> : null}
          {urgent ? <TriangleAlert size={11} strokeWidth={2.6} color={semantic.colors.danger} /> : null}
          <Text variant="caption" style={{ fontWeight: "700", color: eyebrowColor, textTransform: "uppercase", letterSpacing: 0.5, fontSize: 10.5 }}>
            {urgent ? "Urgent" : typeLabel(item)}
          </Text>
          {date ? <Text variant="caption" tone="textMuted" numberOfLines={1} style={{ fontSize: 10.5, flexShrink: 1 }}>· {date}</Text> : null}
        </View>
        <Text variant="body" numberOfLines={2} style={{ fontWeight: "800", color: semantic.colors.text }}>{item.title}</Text>
        {item.summary ? (
          <Text variant="caption" tone="textMuted" numberOfLines={compact ? 1 : 3} style={{ lineHeight: 17 }}>{item.summary}</Text>
        ) : null}
        <CardMeta item={item} compact={compact} />
      </View>
    </Pressable>
  );
}

/** Loading placeholder shaped like a card. */
export function NewsCardSkeleton({ index = 0 }: { index?: number }) {
  return (
    <View style={{ borderRadius: radius.xl, overflow: "hidden", backgroundColor: semantic.colors.surface, borderWidth: 1, borderColor: semantic.colors.borderLight, opacity: 1 - index * 0.25 }}>
      <View style={{ aspectRatio: 16 / 9, backgroundColor: semantic.colors.surfaceMuted }} />
      <View style={{ padding: spacing.lgx, gap: spacing.md }}>
        <View style={{ height: 10, width: "35%", borderRadius: radius.xs, backgroundColor: semantic.colors.surfaceMuted }} />
        <View style={{ height: 16, width: "85%", borderRadius: radius.xs, backgroundColor: semantic.colors.surfaceMuted }} />
        <View style={{ height: 12, width: "60%", borderRadius: radius.xs, backgroundColor: semantic.colors.surfaceMuted }} />
      </View>
    </View>
  );
}
