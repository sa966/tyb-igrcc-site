import React, { useCallback, useEffect, useState } from "react";
import { Modal, ScrollView, View } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { LinearGradient } from "expo-linear-gradient";
import { Check, X } from "lucide-react-native";
import { Button, IconButton, Text } from "@tyb/ui-native";
import { palette, radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { MembershipRenewal } from "@tyb/schema";
import { GolfLottie } from "../../components/golf-lottie";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { useFeatureFlag } from "../../lib/feature-flags";
import { useMembershipRenewal } from "../../lib/use-membership-renewal";

const DISMISSED_KEY = "tyb.renewal-prompt.dismissed";
const HERO_HEIGHT = 340;

const POINTS = [
  "Book tee times and enter tournaments",
  "Your TYB number stays the same",
  "Nothing renews automatically",
];

const today = () => new Date().toISOString().slice(0, 10);

/**
 * Full-screen prompt shown when the app opens while the annual subscription
 * for next year is open and unpaid. "Remind me later" hides it until tomorrow;
 * it stays out of the way once the subscription is paid.
 */
export function RenewalPromptHost() {
  const { profile } = useAuth();
  // Off until the club switches `annual_subscription_prompt` on in the admin.
  const { enabled: promptOn } = useFeatureFlag("annual_subscription_prompt");
  const [renewal, setRenewal] = useState<MembershipRenewal | null>(null);
  const [visible, setVisible] = useState(false);

  const load = useCallback(async () => {
    if (!promptOn || !profile?.id) return;
    try {
      const details = await client().getMembershipDetails(profile.id);
      const r = details?.renewal;
      if (!r?.can_renew || !r.plan_id) {
        setVisible(false);
        return;
      }
      setRenewal(r);
      const dismissed = await AsyncStorage.getItem(DISMISSED_KEY).catch(() => null);
      setVisible(dismissed !== today());
    } catch {
      // Not a member, offline or signed out: nothing to prompt.
    }
  }, [profile?.id, promptOn]);

  useEffect(() => {
    void load();
  }, [load]);

  const { renew, renewing } = useMembershipRenewal(() => void load());

  const dismiss = useCallback(() => {
    setVisible(false);
    void AsyncStorage.setItem(DISMISSED_KEY, today()).catch(() => {});
  }, []);

  if (!promptOn || !visible || !renewal) return null;

  const amount = renewal.amount != null ? Number(renewal.amount) : null;

  return (
    <Modal visible animationType="slide" onRequestClose={dismiss} statusBarTranslucent>
      <View style={{ flex: 1, backgroundColor: semantic.colors.brandStrong }}>
        <View style={{ height: HERO_HEIGHT, position: "absolute", left: 0, right: 0, top: 0 }}>
          <GolfLottie style={{ width: "100%", height: HERO_HEIGHT }} />
          <LinearGradient
            colors={["rgba(15,45,31,0)", "rgba(15,45,31,0.6)", semantic.colors.brandStrong]}
            locations={[0.35, 0.75, 1]}
            style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: HERO_HEIGHT * 0.7 }}
          />
        </View>

        <View style={{ position: "absolute", top: spacing.xl3, right: spacing.lg }}>
          <IconButton
            icon={X}
            label="Remind me later"
            onPress={dismiss}
            size={44}
            iconSize={18}
            color={palette.white}
            background="rgba(15,45,31,0.5)"
          />
        </View>

        <ScrollView
          contentContainerStyle={{ flexGrow: 1, justifyContent: "flex-end", padding: spacing.xl3, paddingTop: HERO_HEIGHT - 70, gap: spacing.lgx }}
          showsVerticalScrollIndicator={false}
        >
          <View style={{ gap: spacing.sm }}>
            <Text variant="eyebrow" style={{ color: semantic.colors.accentBright, letterSpacing: 2 }}>
              ANNUAL SUBSCRIPTION
            </Text>
            <Text font="serif" style={{ fontSize: 36, fontWeight: "700", lineHeight: 40, color: semantic.colors.textInverse }}>
              Your {renewal.year} membership is open
            </Text>
            {renewal.message ? (
              <Text variant="body" style={{ fontSize: 14, lineHeight: 20, color: semantic.colors.accentBright }}>
                {renewal.message}
              </Text>
            ) : null}
          </View>

          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              padding: spacing.lg,
              borderRadius: radius.xl,
              borderWidth: 1,
              borderColor: "rgba(224,179,85,0.45)",
              backgroundColor: "rgba(246,242,233,0.08)",
            }}
          >
            <View style={{ flexShrink: 1, gap: 2 }}>
              <Text variant="meta" style={{ color: semantic.colors.textInverseSoft }}>
                {renewal.plan_name ?? "Membership"}
              </Text>
              <Text variant="caption" style={{ color: semantic.colors.textInverseMuted }}>
                One payment per year
              </Text>
            </View>
            <Text font="serif" style={{ fontSize: 28, fontWeight: "700", color: semantic.colors.accentBright }}>
              {amount != null ? formatNaira(amount) : ""}
            </Text>
          </View>

          <View style={{ gap: spacing.smd }}>
            {POINTS.map((point) => (
              <View key={point} style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                <Check size={17} strokeWidth={2.6} color={semantic.colors.accentBright} />
                <Text variant="body" style={{ fontSize: 14, color: semantic.colors.textInverse }}>
                  {point}
                </Text>
              </View>
            ))}
          </View>

          <View style={{ gap: spacing.smd, marginTop: spacing.sm }}>
            <Button
              tone="accent"
              label={`Pay ${amount != null ? formatNaira(amount) : "now"}`}
              loading={renewing}
              disabled={renewing}
              onPress={() => void renew(renewal, true)}
              style={{ backgroundColor: semantic.colors.accentBright }}
              accessibilityHint="Opens the secure Paystack checkout: card, bank transfer or USSD"
            />
            <Button tone="ghost" label="Remind me later" onPress={dismiss} labelStyle={{ color: semantic.colors.textInverseSoft }} />
          </View>
        </ScrollView>
      </View>
    </Modal>
  );
}
