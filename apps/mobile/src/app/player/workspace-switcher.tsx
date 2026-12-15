import React from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { Check } from "lucide-react-native";
import { Pressable, Screen, Text, BackButton } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { WorkspaceId } from "@tyb/schema";
import { allowedWorkspaces, useAuth } from "../../lib/auth-context";

const WORKSPACES: { id: WorkspaceId; title: string; subtitle: string; to: "/player" | "/starter" | "/marshal" }[] = [
  { id: "player", title: "Player", subtitle: "Book rounds, play & track your game", to: "/player" },
  { id: "starter", title: "Starter", subtitle: "Manage tee times & check-ins", to: "/starter" },
  { id: "marshal", title: "Marshal", subtitle: "Live rounds & tournament scoring", to: "/marshal" },
];

export default function WorkspaceSwitcherScreen() {
  const { profile, workspace, switchWorkspace } = useAuth();
  const allowed = allowedWorkspaces(profile?.account_type, profile?.is_tournament_scorer);

  return (
    <Screen>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl }}>
        <BackButton arrow onPress={() => router.back()} />
        <Text variant="display" style={{ fontSize: 26, color: semantic.colors.text }}>Switch role</Text>
        <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd }}>
          {"Pick the role you're working in."}
        </Text>

        <View style={{ marginTop: spacing.xl5, gap: spacing.lgx }}>
          {WORKSPACES.filter((w) => allowed.includes(w.id)).map((w) => {
            const active = workspace === w.id;
            return (
              <Pressable
                key={w.id}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                onPress={async () => {
                  await switchWorkspace(w.id);
                  router.replace(w.to);
                }}
                accessibilityLabel={`${w.title}. ${w.subtitle}${active ? ". Current role" : ""}`}
                style={{
                  flexDirection: "row",
                  alignItems: "center",
                  gap: spacing.lgx,
                  minHeight: 72,
                  borderRadius: radius.xl,
                  borderWidth: active ? 2 : 1,
                  borderColor: active ? semantic.colors.brand : semantic.colors.borderLight,
                  backgroundColor: semantic.colors.surface,
                  padding: spacing.lgx,
                }}
              >
                <View style={{ flex: 1 }}>
                  <Text style={{ fontSize: 18, fontWeight: "800", color: semantic.colors.text }}>{w.title}</Text>
                  <Text variant="body" tone="textMuted">{active ? "You're here now" : w.subtitle}</Text>
                </View>
                {active ? (
                  <View style={{ width: 24, height: 24, borderRadius: radius.full, backgroundColor: semantic.colors.brand, alignItems: "center", justifyContent: "center" }}>
                    <Check size={14} strokeWidth={3.2} color={semantic.colors.textInverse} />
                  </View>
                ) : null}
              </Pressable>
            );
          })}
        </View>
      </View>
    </Screen>
  );
}
