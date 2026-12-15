import React, { useCallback, useEffect, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import {
  ArrowUpRight, Bell, ChevronRight, Crown, Fingerprint, LifeBuoy, LogOut,
  Newspaper, Pencil, Plus, Wallet as WalletIcon,
} from "lucide-react-native";
import { Avatar, Button, Chip, HandicapBadge, Pressable, Switch, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { Achievement, Booking } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { confirmSignOut } from "../../features/round/sign-out-guard";
import { membershipLabel } from "../../lib/membership-label";
import { useBiometricPref } from "../../lib/biometric-prefs";
import { RoleScreen } from "../../components/role-screen";
import { client } from "../../lib/client";
import { dateLabel } from "../../features/player/home-data";
import { useCachedResource } from "../../lib/resource-cache";
import { gradeFor } from "../../lib/grade-for";
import { TOPUP_AMOUNTS, useWalletTopup } from "../../lib/use-wallet-topup";
import { AchievementShelf } from "../../features/achievements/AchievementShelf";
import { useFeatureFlag } from "../../lib/feature-flags";
import { checkForNewAchievements } from "../../features/achievements/celebrations";
import { OtherTopupAmount } from "../../features/wallet/OtherTopupAmount";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

interface TxRow {
  id: string;
  reference: string;
  label: string;
  amount: number;
  date: string;
  direction: "debit" | "credit";
}

export default function PlayerProfileScreen() {
  const achievementsOn = useFeatureFlag("achievements").enabled;
  const { profile, workspace, logout } = useAuth();
  const biometric = useBiometricPref();

  // Shares the "wallet:balance" cache key with the home screen, so whichever
  // one fetched most recently shows instantly on the other too, instead of
  // both flashing back to null on every tab switch (this app remounts tab
  // screens via router.replace rather than keeping them mounted).
  const [balance, setBalance] = useCachedResource<number | null>("wallet:balance", null);
  const [txRows, setTxRows] = useCachedResource<TxRow[]>("profile:txRows", []);
  const [achievements, setAchievements] = useCachedResource<Achievement[]>("profile:achievements", []);
  const refreshWallet = useCallback(() => {
    client().getWallet().then((w) => setBalance(w.balance)).catch(() => {});
  }, [setBalance]);
  const { toppingUp, setToppingUp, topupAmount, setTopupAmount, topupBusy, topupError, confirmTopup, reset } = useWalletTopup(refreshWallet);

  const name = profile ? [profile.first_name, profile.last_name].filter(Boolean).join(" ") || "Golfer" : "Golfer";
  // Plan names usually already end in "Membership" ("Junior Membership").
  const roundsPlayed = profile?.stats?.total_rounds ?? profile?.total_rounds ?? 0;
  const plan = (profile?.membership_plan ?? "Free").replace(/\s+membership$/i, "");
  const isActive = profile?.has_active_membership ?? false;

  // On every focus: membership renewal, payments and refunds on pushed screens change these.
  const load = useCallback(() => {
      const api = client();
      return Promise.all([
        api.getWallet().then((w) => setBalance(w.balance)).catch(() => {}),
        api.getMyBookings().then((list: Booking[]) => {
          setTxRows(
            list.map((b) => ({
              id: b.id,
              reference: b.booking_reference,
              label: "Tee time booking",
              amount: b.total_price,
              date: b.booking_date,
              direction: "debit" as const,
            })),
          );
        }).catch(() => {}),
        api.getAchievements().then((res) => {
          setAchievements(res.achievements);
          if (profile?.id) void checkForNewAchievements(profile.id, res.achievements);
        }).catch(() => {}),
      ]);
    }, []);
  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  return (
    <RoleScreen workspace={workspace} activeTab="profile" background="brand" statusBar="light" onRefresh={load}>
      <View style={{ backgroundColor: semantic.colors.brand, paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl5 + spacing.xxl }}>
        <View style={{ flexDirection: "row", alignItems: "flex-start" }}>
          <View style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.lgx }}>
            <Avatar name={name} source={profile?.avatar_url} size={56} ringColor={semantic.colors.accent} ringWidth={2} />
            <View style={{ flex: 1 }}>
              <Text variant="display" numberOfLines={1} style={{ color: semantic.colors.textInverse, fontSize: 20 }}>{name}</Text>
              <Text variant="meta" numberOfLines={1} tone="textInverseMuted">
                {profile?.username ? `@${profile.username} · ` : ""}{membershipLabel(profile)}{profile?.membership_standing === "active" && profile.membership_number ? ` · ${profile.membership_number}` : ""}
              </Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.smd }}>
                {profile?.handicap != null ? (
                  <HandicapBadge grade={gradeFor(profile.handicap)} index={profile.handicap} />
                ) : null}
                <View style={{ borderRadius: radius.sm, backgroundColor: "rgba(255,255,255,0.1)", paddingHorizontal: spacing.smd, paddingVertical: 2 }}>
                  <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>
                    {roundsPlayed} {roundsPlayed === 1 ? "round" : "rounds"}
                  </Text>
                </View>
              </View>
            </View>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Edit profile"
            hitSlop={8}
            onPress={() => router.push("/player/profile-edit")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.xs, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.12)", borderWidth: 1, borderColor: "rgba(255,255,255,0.2)", paddingHorizontal: spacing.mdg, paddingVertical: spacing.smd }}
          >
            <Pencil size={13} strokeWidth={2.6} color={semantic.colors.textInverse} />
            <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>Edit</Text>
          </Pressable>
        </View>
      </View>

      <View style={{ flex: 1, marginTop: -32, backgroundColor: semantic.colors.background, borderTopLeftRadius: 32, borderTopRightRadius: 32, paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl5 }}>

        <View style={{ borderRadius: radius.xl3, backgroundColor: semantic.colors.brand, padding: spacing.xl, gap: spacing.mdg }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
            <WalletIcon size={16} strokeWidth={2.4} color={semantic.colors.textInverseMuted} />
            <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, textTransform: "uppercase", letterSpacing: 1, fontWeight: "700" }}>
              TYB Wallet
            </Text>
          </View>
          <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: 32, fontWeight: "800" }}>
            {balance == null ? "—" : formatNaira(balance)}
          </Text>

          {toppingUp ? (
            <View style={{ gap: spacing.mdg, marginTop: spacing.smd }}>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd }}>
                {TOPUP_AMOUNTS.map((amt) => (
                  <Pressable
                    key={amt}
                    accessibilityRole="button"
                    onPress={() => setTopupAmount(amt)}
                    style={{
                      paddingHorizontal: spacing.lgx,
                      paddingVertical: spacing.smd,
                      borderRadius: radius.full,
                      backgroundColor: topupAmount === amt ? semantic.colors.accent : "rgba(255,255,255,0.12)",
                    }}
                  >
                    <Text variant="meta" style={{ fontWeight: "700", color: topupAmount === amt ? semantic.colors.textOnGold : semantic.colors.textInverse }}>
                      {formatNaira(amt)}
                    </Text>
                  </Pressable>
                ))}
              </View>
              <OtherTopupAmount amount={topupAmount} onChange={setTopupAmount} />
              {topupError ? <Text variant="caption" style={{ color: "#FFD9A0" }}>{topupError}</Text> : null}
              <View style={{ flexDirection: "row", gap: spacing.mdg }}>
                <Button tone="ghost" label="Cancel" onPress={() => reset()} style={{ flex: 1 }} />
                <Button label="Add funds" loading={topupBusy} disabled={!topupAmount} onPress={() => void confirmTopup()} style={{ flex: 1 }} />
              </View>
            </View>
          ) : (
            <Pressable
              accessibilityRole="button"
              onPress={() => setToppingUp(true)}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.smd, borderRadius: radius.full, backgroundColor: semantic.colors.accent, paddingVertical: spacing.mdg }}
            >
              <Plus size={14} strokeWidth={3} color={semantic.colors.textOnGold} />
              <Text variant="meta" style={{ fontWeight: "700", color: semantic.colors.textOnGold }}>Top up</Text>
            </Pressable>
          )}
        </View>

        <Pressable
          accessibilityRole="button"
          onPress={() => router.push("/player/membership")}
          style={{ borderRadius: 24, borderWidth: 1, borderColor: semantic.colors.accent, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
        >
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
              <View style={{ width: 32, height: 32, borderRadius: radius.lg, backgroundColor: semantic.colors.accentSoft, alignItems: "center", justifyContent: "center" }}>
                <Crown size={16} strokeWidth={2.5} color={semantic.colors.accentStrong} />
              </View>
              <View>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{plan} membership</Text>
                <Text variant="meta" tone="textMuted">{isActive ? "Active subscription" : profile?.membership_number ? "No active subscription" : "Club member? Link your membership"}</Text>
              </View>
            </View>
            <Chip tone={isActive ? "paid" : "unpaid"} label={isActive ? "Active" : "Inactive"} />
          </View>
        </Pressable>

        {achievementsOn ? <AchievementShelf achievements={achievements} /> : null}

        {txRows.length > 0 && (
          <View style={{ gap: spacing.mdg }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
              <Text variant="label" style={{ color: semantic.colors.text }}>Recent activity</Text>
              <Pressable accessibilityRole="button" onPress={() => router.push("/player/transactions")}>
                <Text variant="caption" style={{ color: semantic.colors.brand, fontWeight: "700" }}>View all</Text>
              </Pressable>
            </View>
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              {txRows.slice(0, 3).map((r, i) => (
                <View key={r.id} style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}>
                  <View style={{ width: 36, height: 36, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                    <ArrowUpRight size={14} strokeWidth={2.6} color={semantic.colors.textMuted} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{r.label}</Text>
                    <Text variant="caption" tone="textMuted">{dateLabel(r.date)}</Text>
                  </View>
                  <Text font="display" style={{ fontSize: 14, fontWeight: "800", color: semantic.colors.text }}>
                    −{formatNaira(r.amount)}
                  </Text>
                </View>
              ))}
            </View>
          </View>
        )}

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Club news"
          onPress={() => router.push("/player/news" as never)}
          style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
        >
          <View style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
            <Newspaper size={16} strokeWidth={2.4} color={semantic.colors.brand} />
          </View>
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Club news</Text>
            <Text variant="caption" tone="textMuted">Events, announcements and RSVPs</Text>
          </View>
          <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
        </Pressable>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Notifications and settings"
          onPress={() => router.push("/player/settings")}
          style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
        >
          <View style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
            <Bell size={16} strokeWidth={2.4} color={semantic.colors.brand} />
          </View>
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Notifications & settings</Text>
            <Text variant="caption" tone="textMuted">What we send you, booking nudges and reminders</Text>
          </View>
          <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
        </Pressable>

        {biometric.hasHardware ? (
          <View style={{ gap: spacing.mdg }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
              <Fingerprint size={14} strokeWidth={2.4} color={semantic.colors.brand} />
              <Text variant="label" style={{ color: semantic.colors.text }}>Security</Text>
            </View>
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx }}>
                <View style={{ flex: 1 }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>Quick unlock</Text>
                  <Text variant="caption" tone="textMuted">
                    {biometric.available
                      ? "Use Face ID or Touch ID instead of your password"
                      : "Set up Face ID or Touch ID in your device settings first"}
                  </Text>
                </View>
                <Switch
                  value={biometric.enabled}
                  onValueChange={biometric.setEnabled}
                  disabled={!biometric.available}
                  accessibilityLabel="Quick unlock"
                />
              </View>
            </View>
          </View>
        ) : null}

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

        <Pressable
          accessibilityRole="button"
          onPress={async () => {
            if (!(await confirmSignOut())) return;
            try { await logout(); } catch {}
            router.replace("/welcome");
          }}
          style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
        >
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <LogOut size={16} strokeWidth={2.4} color={semantic.colors.danger} />
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.danger }}>Sign out</Text>
          </View>
          <ChevronRight size={16} strokeWidth={3} color={semantic.colors.textMuted} />
        </Pressable>
      </View>
    </RoleScreen>
  );
}
