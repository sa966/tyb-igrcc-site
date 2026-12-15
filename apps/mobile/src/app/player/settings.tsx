import React from "react";
import { Linking, View } from "react-native";
import { router } from "expo-router";
import { BookOpen, ChevronRight, FileText, Fingerprint, LifeBuoy, LogOut, ShieldCheck, Trash2 } from "lucide-react-native";
import { Avatar, Pressable, Screen, Switch, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { confirmSignOut } from "../../features/round/sign-out-guard";
import { membershipLabel } from "../../lib/membership-label";
import { useBiometricPref } from "../../lib/biometric-prefs";
import { legalUrl, useRemoteConfig, type LegalPage } from "../../lib/remote-config";
import { NotificationSettingsSection } from "../../features/notifications/settings-section";

const LEGAL_ROWS: { page: LegalPage; label: string; icon: typeof FileText }[] = [
  { page: "privacy", label: "Privacy Policy", icon: ShieldCheck },
  { page: "terms", label: "Terms of Use", icon: FileText },
  { page: "clubRules", label: "Club Rules", icon: BookOpen },
];

export default function SettingsScreen() {
  const { profile, logout } = useAuth();
  useRemoteConfig(); // re-render once legal page URLs load
  const biometric = useBiometricPref();

  const name = profile ? [profile.first_name, profile.last_name].filter(Boolean).join(" ") || "Golfer" : "Golfer";

  return (
    <Screen>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Settings</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl5 }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx }}>
          <Avatar name={name} source={profile?.avatar_url} size={48} />
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{name}</Text>
            <Text variant="caption" tone="textMuted" numberOfLines={1}>
              {profile?.username ? `@${profile.username} · ` : ""}{membershipLabel(profile)}{profile?.membership_standing === "active" && profile.membership_number ? ` · ${profile.membership_number}` : ""}
            </Text>
          </View>
        </View>

        <NotificationSettingsSection />

        <View style={{ gap: spacing.mdg }}>
          <Text variant="label" style={{ color: semantic.colors.text }}>Account</Text>
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx }}>
              <ShieldCheck size={16} strokeWidth={2.4} color={semantic.colors.brand} />
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Membership</Text>
                <Text variant="caption" tone="textMuted">{profile?.membership_number ?? "—"} · {profile?.membership_plan ?? "Free"} plan</Text>
              </View>
            </View>
          </View>
        </View>

        {biometric.hasHardware ? (
          <View style={{ gap: spacing.mdg }}>
            <Text variant="label" style={{ color: semantic.colors.text }}>Security</Text>
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx }}>
                <Fingerprint size={16} strokeWidth={2.4} color={biometric.available ? semantic.colors.brand : semantic.colors.textMuted} />
                <View style={{ flex: 1 }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Quick unlock</Text>
                  <Text variant="caption" tone="textMuted">
                    {biometric.available
                      ? "Use Face ID or Touch ID instead of your password"
                      : "Set up Face ID or Touch ID in your device settings first"}
                  </Text>
                </View>
                <Switch
                  accessibilityLabel="Quick unlock"
                  value={biometric.enabled}
                  onValueChange={biometric.setEnabled}
                  disabled={!biometric.available}
                />
              </View>
            </View>
          </View>
        ) : null}

        <View style={{ gap: spacing.mdg }}>
          <Text variant="label" style={{ color: semantic.colors.text }}>Support</Text>
          <Pressable
            accessibilityRole="button"
            onPress={() => router.push("/player/support" as never)}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
          >
            <LifeBuoy size={16} strokeWidth={2.4} color={semantic.colors.brand} />
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Help & support</Text>
              <Text variant="caption" tone="textMuted">Contact the club, refunds and booking problems</Text>
            </View>
            <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
          </Pressable>
        </View>

        <View style={{ gap: spacing.mdg }}>
          <Text variant="label" style={{ color: semantic.colors.text }}>Legal</Text>
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
            {LEGAL_ROWS.map(({ page, label, icon: Icon }, i) => (
              <Pressable
                key={page}
                accessibilityRole="link"
                accessibilityLabel={label}
                onPress={() => Linking.openURL(legalUrl(page)).catch(() => {})}
                style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}
              >
                <Icon size={16} strokeWidth={2.4} color={semantic.colors.brand} />
                <Text variant="body" style={{ flex: 1, fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{label}</Text>
                <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
              </Pressable>
            ))}
          </View>
        </View>

        <Pressable
          accessibilityRole="button"
          onPress={async () => {
            if (!(await confirmSignOut())) return;
            try { await logout(); } catch {}
            router.replace("/welcome");
          }}
          style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
        >
          <LogOut size={16} strokeWidth={2.4} color={semantic.colors.danger} />
          <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.danger }}>Sign out</Text>
        </Pressable>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Delete my account"
          onPress={() => router.push("/player/delete-account")}
          style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.smd, alignSelf: "center" }}
        >
          <Trash2 size={14} strokeWidth={2.4} color={semantic.colors.danger} />
          <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.danger }}>Delete my account</Text>
        </Pressable>
      </View>
    </Screen>
  );
}
