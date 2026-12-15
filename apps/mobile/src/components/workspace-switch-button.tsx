import React from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ArrowLeftRight } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { WorkspaceId } from "@tyb/schema";
import { allowedWorkspaces, useAuth } from "../lib/auth-context";

const ROLE: Record<WorkspaceId, string> = { player: "Player", starter: "Starter", marshal: "Marshal" };

/** Header button (on the green banner) that opens the role switcher;
 *  nothing for an account with a single role. */
export function WorkspaceSwitchButton({ workspace }: { workspace: WorkspaceId }) {
  const { profile } = useAuth();
  if (allowedWorkspaces(profile?.account_type, profile?.is_tournament_scorer).length <= 1) return null;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Switch role. You're in the ${ROLE[workspace]} workspace.`}
      onPress={() => router.push("/player/workspace-switcher")}
      hitSlop={6}
      style={({ pressed }) => ({
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.smd,
        minHeight: 44,
        borderRadius: radius.full,
        backgroundColor: pressed ? "rgba(255,255,255,0.28)" : "rgba(255,255,255,0.16)",
        borderWidth: 1,
        borderColor: "rgba(255,255,255,0.35)",
        paddingLeft: spacing.mdg,
        paddingRight: spacing.lg,
      })}
    >
      <View style={{ width: 28, height: 28, borderRadius: radius.full, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}>
        <ArrowLeftRight size={15} strokeWidth={2.6} color={semantic.colors.brand} />
      </View>
      <View>
        <Text style={{ fontSize: 11, color: "rgba(255,255,255,0.75)", fontWeight: "600" }}>{ROLE[workspace]}</Text>
        <Text style={{ fontSize: 14, color: semantic.colors.textInverse, fontWeight: "800" }}>Switch role</Text>
      </View>
    </Pressable>
  );
}
