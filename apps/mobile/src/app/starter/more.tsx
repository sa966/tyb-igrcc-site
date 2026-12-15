import React from "react";
import { Linking, View } from "react-native";
import { router } from "expo-router";
import { ChevronRight, Info, KeyRound, LifeBuoy, LogOut } from "lucide-react-native";
import { Button, dialog, Pressable, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { useRemoteConfig } from "../../lib/remote-config";
import { RoleScreen } from "../../components/role-screen";

export default function StarterMoreScreen() {
  const { workspace, profile, logout } = useAuth();
  const { supportEmail } = useRemoteConfig();

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="more"
      footer={
        <View style={{ borderTopWidth: 1, borderTopColor: semantic.colors.borderLight, backgroundColor: "rgba(255,255,255,0.95)", paddingHorizontal: spacing.xl, paddingVertical: spacing.lg }}>
          <Button tone="danger" icon={LogOut} label="Sign out" onPress={async () => { try { await logout(); } catch {} router.replace("/welcome"); }} />
        </View>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.replace("/starter")} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>More</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.lgx }}>
        <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.xl, gap: spacing.smd }}>
          <Text variant="label" style={{ color: semantic.colors.text }}>Signed in as</Text>
          <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
            {[profile?.first_name, profile?.last_name].filter(Boolean).join(" ") || "Starter"}
          </Text>
          <Text variant="caption" tone="textMuted">
            {[
              profile?.account_type ? profile.account_type.charAt(0).toUpperCase() + profile.account_type.slice(1) : null,
              profile?.username || profile?.email || null,
            ]
              .filter((v, i, all): v is string => Boolean(v) && all.findIndex((o) => o?.toLowerCase() === v?.toLowerCase()) === i)
              .join(" · ") || "—"}
          </Text>
        </View>

        <View style={{ gap: spacing.mdg }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
            <View style={{ width: 36, height: 36, borderRadius: radius.md, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <Info size={16} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Starter desk</Text>
              <Text variant="caption" tone="textMuted">Manage tee times, check-ins and walk-ins</Text>
            </View>
          </View>
          <Pressable
            accessibilityRole="button"
            onPress={() => router.push("/starter/sign-in-code")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
          >
            <View style={{ width: 36, height: 36, borderRadius: radius.md, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <KeyRound size={16} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Member sign-in code</Text>
              <Text variant="caption" tone="textMuted">For members with no email who can't sign in</Text>
            </View>
            <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
          </Pressable>
          {supportEmail ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => {
                Linking.openURL(`mailto:${supportEmail}`).catch(() => {
                  dialog.alert("Help & support", `Email ${supportEmail} for assistance.`);
                });
              }}
              style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
            >
              <View style={{ width: 36, height: 36, borderRadius: radius.md, backgroundColor: semantic.colors.accentSoft, alignItems: "center", justifyContent: "center" }}>
                <LifeBuoy size={16} strokeWidth={2.4} color={semantic.colors.accentStrong} />
              </View>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Help & support</Text>
                <Text variant="caption" tone="textMuted">Email {supportEmail} for assistance</Text>
              </View>
              <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
            </Pressable>
          ) : null}
        </View>
      </View>
    </RoleScreen>
  );
}
