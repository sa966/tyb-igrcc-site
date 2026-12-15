import React, { useCallback, useEffect, useState } from "react";
import { View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { Button, Text } from "@tyb/ui-native";
import { palette, radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { MembershipRenewal } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { useAutoRefresh } from "../../lib/use-auto-refresh";
import { useMembershipRenewal } from "../../lib/use-membership-renewal";

/**
 * Home-screen banner for the annual subscription: one tap to the Paystack
 * checkout while the member still has to pay. When nothing is due (paid, not
 * open yet, payments off, not a member) it renders `fallback` instead, so the
 * slot is never empty.
 */
export function SubscriptionBanner({ fallback = null }: { fallback?: React.ReactNode }) {
  const { profile } = useAuth();
  const [renewal, setRenewal] = useState<MembershipRenewal | null>(null);

  const profileId = profile?.id;
  const load = useCallback(async () => {
    if (!profileId) return;
    try {
      const details = await client().getMembershipDetails(profileId);
      setRenewal(details?.renewal ?? null);
    } catch {
      // Offline or not a member: leave whatever is shown.
    }
  }, [profileId]);

  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  const { renew, renewing } = useMembershipRenewal(() => void load());

  if (!renewal?.can_renew || !renewal.plan_id) return <>{fallback}</>;

  const amount = renewal.amount != null ? Number(renewal.amount) : null;
  const overdue = Boolean(renewal.deadline_passed);
  const dueLine = renewal.deadline_label
    ? overdue
      ? `Due ${renewal.deadline_label}`
      : `Pay before ${renewal.deadline_label}`
    : "Pay once a year";

  return (
    <View style={{ marginTop: spacing.xl3 }}>
      <LinearGradient
        colors={[palette.fairway[800], palette.fairway[600]]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={{ borderRadius: radius.xl, padding: spacing.xl, gap: spacing.lgx }}
      >
        <View style={{ gap: spacing.xs }}>
          <Text variant="eyebrow" style={{ color: semantic.colors.accentBright, letterSpacing: 2 }}>
            ANNUAL SUBSCRIPTION
          </Text>
          <Text font="serif" style={{ fontSize: 26, fontWeight: "700", lineHeight: 30, color: semantic.colors.textInverse }}>
            {renewal.year} subscription is open
          </Text>
          <Text variant="body" style={{ fontSize: 14, color: semantic.colors.textInverseSoft }}>
            {dueLine}
          </Text>
        </View>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: spacing.lg }}>
          <Text font="serif" style={{ fontSize: 28, fontWeight: "700", color: semantic.colors.accentBright }}>
            {amount != null ? formatNaira(amount) : ""}
          </Text>
          <View style={{ flexShrink: 1, minWidth: 140 }}>
            <Button
              tone="accent"
              label="Pay now"
              loading={renewing}
              disabled={renewing}
              onPress={() => void renew(renewal, true)}
              style={{ backgroundColor: semantic.colors.accentBright }}
              accessibilityHint="Opens the secure Paystack checkout: card, bank transfer or USSD"
            />
          </View>
        </View>
      </LinearGradient>
    </View>
  );
}
