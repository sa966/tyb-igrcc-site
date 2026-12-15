import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { CreditCard } from "lucide-react-native";
import { Chip, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import type { ChipTone } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { dateLabel } from "../../features/player/home-data";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** Mirrors membership.tsx's status color mapping. */
function statusTone(status: string | undefined): ChipTone {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "paid") return "paid";
  if (s === "pending" || s === "new") return "queued";
  if (s === "unpaid" || s === "cancelled" || s.startsWith("expired") || s === "inactive") return "danger";
  if (s.startsWith("upcoming")) return "queued";
  return "muted";
}

export default function MembershipHistoryScreen() {
  const { profile } = useAuth();
  const [records, setRecords] = useState<Array<{ id: string; status?: string; planName?: string; membershipNumber?: string; joinedDate?: string; duesAmount?: number; year?: number }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // `silent` (pull/auto refresh) keeps what's shown: no spinner, no error swap.
  const profileId = profile?.id;
  const profileNumber = profile?.membership_number;
  const load = useCallback((silent = false) => {
    if (!profileId) return Promise.resolve();
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    return client()
      .getMembershipDetails(profileId)
      .then((details) => {
        setRecords(
          (details.memberships ?? [])
            // Annual subscriptions only: the one-time joining fee isn't a due.
            // (An older server sends no fee_kind: show everything then.)
            .filter((m) => !m.fee_kind || m.fee_kind === "annual")
            .map((m) => ({
            id: m.id,
            // "Active", "Upcoming (2027)" or "Expired (2025)" for a past year.
            status: m.display_status ?? m.status,
            planName: m.plan?.plan_name,
            // One permanent number per member, the same on every year.
            membershipNumber: m.membership_number ?? profileNumber,
            year: m.period_year,
            joinedDate: m.joined_date ?? m.created_at,
            duesAmount: m.annual_amount != null ? Number(m.annual_amount) : undefined,
          })),
        );
        setError(null);
      })
      .catch((e) => {
        if (!silent) setError(loadErrorMessage(e));
      })
      .finally(() => setLoading(false));
  }, [profileId, profileNumber]);

  useEffect(() => {
    void load();
  }, [load]);
  const refresh = useCallback(() => load(true), [load]);
  useAutoRefresh(refresh);

  return (
    <Screen onRefresh={refresh}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Dues history</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.mdg }}>
        {loading ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <ActivityIndicator color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading history…</Text>
          </View>
        ) : error ? (
          <ErrorState title="Couldn't load your dues history" message={error} onRetry={() => void load()} />
        ) : records.length === 0 ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
              <CreditCard size={24} strokeWidth={2.4} color={semantic.colors.textMuted} />
            </View>
            <Text variant="body" tone="textMuted">No annual subscription payments yet</Text>
          </View>
        ) : (
          records.map((r) => (
            <View key={r.id} style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.smd }}>
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                  {r.year ? `${r.year} · ` : ""}Annual subscription
                </Text>
                <Chip tone={statusTone(r.status)} label={r.status ?? "Unknown"} />
              </View>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <Text variant="caption" tone="textMuted">{r.membershipNumber ?? "—"}</Text>
                <Text variant="caption" tone="textMuted">{r.joinedDate ? dateLabel(r.joinedDate) : "—"}</Text>
              </View>
              {r.duesAmount != null ? (
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textAlign: "right" }}>
                  {formatNaira(r.duesAmount)}
                </Text>
              ) : null}
            </View>
          ))
        )}
      </ScrollView>
    </Screen>
  );
}
