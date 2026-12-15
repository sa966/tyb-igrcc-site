import React, { useCallback, useState } from "react";
import { View } from "react-native";
import { router, useFocusEffect } from "expo-router";
import { ChevronRight, TriangleAlert } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNews } from "@tyb/schema";
import { client } from "../../lib/client";
import { newsRoute } from "../../lib/notification-routes";
import { Entrance } from "./entrance";

/** Top-of-Home banner for live urgent club posts (course closures etc).
 *  Renders nothing when there are none or the request fails. */
export function UrgentNewsBanner() {
  const [items, setItems] = useState<ClubNews[]>([]);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      client()
        .getUrgentClubNews()
        .then((list) => !cancelled && setItems(Array.isArray(list) ? list : []))
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, []),
  );

  const item = items[0];
  if (!item) return null;
  const more = items.length - 1;

  return (
    <Entrance style={{ marginBottom: spacing.lg }}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Urgent club notice: ${item.title}. Opens the notice.`}
        onPress={() => router.push((more > 0 ? "/player/news" : newsRoute(item.id)) as never)}
        style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, backgroundColor: semantic.colors.danger, paddingVertical: spacing.mdg, paddingHorizontal: spacing.lg }}
      >
        <View style={{ width: 30, height: 30, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.18)", alignItems: "center", justifyContent: "center" }}>
          <TriangleAlert size={16} strokeWidth={2.4} color={semantic.colors.textInverse} />
        </View>
        <View style={{ flex: 1 }}>
          <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "800", letterSpacing: 0.5, textTransform: "uppercase", fontSize: 10 }}>
            Urgent{more > 0 ? ` · ${more + 1} notices` : ""}
          </Text>
          <Text variant="body" numberOfLines={2} style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>{item.title}</Text>
        </View>
        <ChevronRight size={16} strokeWidth={2.6} color={semantic.colors.textInverse} />
      </Pressable>
    </Entrance>
  );
}
