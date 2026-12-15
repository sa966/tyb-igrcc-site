import React from "react";
import { View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { Lock } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Achievement } from "@tyb/schema";
import { showAchievement } from "./celebrations";
import { AchievementIcon, tierFor } from "./tiers";

/**
 * Profile achievement shelf: a progress bar and a grid of tier-coloured
 * medals. Earned ones are lit and open the interactive badge dialog;
 * locked ones are dimmed with what they take to unlock.
 */
export function AchievementShelf({ achievements }: { achievements: Achievement[] }) {
  if (achievements.length === 0) return null;
  const earnedCount = achievements.filter((a) => a.earned).length;
  const pct = Math.round((earnedCount / achievements.length) * 100);

  return (
    <View style={{ gap: spacing.mdg }}>
      <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" }}>
        <Text variant="label" style={{ color: semantic.colors.text }}>Achievements</Text>
        <Text variant="caption" tone="textMuted" style={{ fontWeight: "700" }}>
          {earnedCount} of {achievements.length} unlocked
        </Text>
      </View>
      <View
        style={{
          borderRadius: radius.xl,
          borderWidth: 1,
          borderColor: semantic.colors.borderLight,
          backgroundColor: semantic.colors.surface,
          padding: spacing.lgx,
          gap: spacing.lgx,
        }}
      >
        <View
          accessibilityRole="progressbar"
          accessibilityValue={{ min: 0, max: achievements.length, now: earnedCount }}
          style={{ height: 6, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, overflow: "hidden" }}
        >
          <LinearGradient
            colors={["#3FA56C", "#E0B355"]}
            start={{ x: 0, y: 0.5 }}
            end={{ x: 1, y: 0.5 }}
            style={{ width: `${Math.max(pct, earnedCount > 0 ? 6 : 0)}%`, height: "100%", borderRadius: radius.full }}
          />
        </View>
        <View style={{ flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", rowGap: spacing.lgx }}>
          {achievements.map((a) => (
            <Medal key={a.id} achievement={a} />
          ))}
        </View>
      </View>
    </View>
  );
}

function Medal({ achievement: a }: { achievement: Achievement }) {
  const tier = tierFor(a);
  const size = 56;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${a.name}, ${a.earned ? "unlocked" : `locked. ${a.description ?? ""}`}`}
      accessibilityHint={a.earned ? "Opens the badge to spin and share" : undefined}
      onPress={() => showAchievement(a, "view")}
      style={{ width: "23%", alignItems: "center", gap: spacing.xs }}
    >
      {a.earned ? (
        <LinearGradient
          colors={tier.rim}
          start={{ x: 0.15, y: 0 }}
          end={{ x: 0.85, y: 1 }}
          style={{
            width: size,
            height: size,
            borderRadius: size / 2,
            alignItems: "center",
            justifyContent: "center",
            shadowColor: tier.face[1],
            shadowOpacity: 0.35,
            shadowRadius: 8,
            shadowOffset: { width: 0, height: 4 },
            elevation: 4,
          }}
        >
          <LinearGradient
            colors={tier.face}
            start={{ x: 0.2, y: 0 }}
            end={{ x: 0.8, y: 1 }}
            style={{ width: size - 8, height: size - 8, borderRadius: (size - 8) / 2, alignItems: "center", justifyContent: "center" }}
          >
            <AchievementIcon achievement={a} size={22} color={tier.ink} />
          </LinearGradient>
        </LinearGradient>
      ) : (
        <View
          style={{
            width: size,
            height: size,
            borderRadius: size / 2,
            borderWidth: 2,
            borderStyle: "dashed",
            borderColor: semantic.colors.borderLight,
            backgroundColor: semantic.colors.surfaceMuted,
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <AchievementIcon achievement={a} size={20} strokeWidth={2} color={semantic.colors.textMuted} opacity={0.45} />
          <View
            style={{
              position: "absolute",
              right: -2,
              bottom: -2,
              width: 20,
              height: 20,
              borderRadius: 10,
              backgroundColor: semantic.colors.surface,
              alignItems: "center",
              justifyContent: "center",
              borderWidth: 1,
              borderColor: semantic.colors.borderLight,
            }}
          >
            <Lock size={10} strokeWidth={2.6} color={semantic.colors.textMuted} />
          </View>
        </View>
      )}
      <Text
        variant="caption"
        numberOfLines={2}
        style={{ fontSize: 10.5, fontWeight: "700", textAlign: "center", color: a.earned ? semantic.colors.text : semantic.colors.textMuted }}
      >
        {a.name}
      </Text>
    </Pressable>
  );
}
