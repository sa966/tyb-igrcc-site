import React, { useCallback, useEffect, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ArrowDownLeft, ArrowUpRight, Plus, ReceiptText, Wallet as WalletIcon } from "lucide-react-native";
import { Button, Chip, EmptyState, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import { client } from "../../lib/client";
import { dateLabel } from "../../features/player/home-data";
import { TOPUP_AMOUNTS, useWalletTopup } from "../../lib/use-wallet-topup";
import { LoadState, loadErrorMessage } from "../../components/load-state";
import { bookingDisplayStatus } from "../../features/booking/status";
import type { ChipTone } from "@tyb/ui-native";
import { OtherTopupAmount } from "../../features/wallet/OtherTopupAmount";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

interface Row {
  id: string;
  reference: string;
  label: string;
  amount: number;
  /** Shown date: the tee date for bookings, the transaction date otherwise. */
  date: string;
  /** When the money moved; orders the feed. */
  sortAt: string;
  status: { label: string; tone: ChipTone };
  direction: "debit" | "credit";
  /** Support link params for "Report a problem"; null when there's nothing to link. */
  support: { booking_id?: string; payment_id?: string } | null;
}

export default function TransactionsScreen() {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [balance, setBalance] = useState<number | null>(null);
  const loadWallet = useCallback(() => {
    return client()
      .getWallet()
      .then((w) => setBalance(w.balance))
      .catch(() => {});
  }, []);
  const { toppingUp, setToppingUp, topupAmount, setTopupAmount, topupBusy, topupError, confirmTopup, reset } = useWalletTopup(loadWallet);

  // State is only set from the promise callbacks, so this is safe to run
  // from the mount effect.
  const loadActivity = useCallback(() => {
    // Either list failing is an error (with Retry), not "no transactions".
    return Promise.all([
      client().getMyBookings(undefined, "all"),
      client().getWalletTransactions(),
    ])
      .then(([bookings, walletTx]) => {
        const fromBookings: Row[] = bookings.map((b) => {
          const s = bookingDisplayStatus(b);
          return {
            id: b.id,
            reference: b.booking_reference,
            label: "Tee time booking",
            amount: b.total_price,
            date: b.tee_date ?? b.booking_date,
            sortAt: b.booking_date,
            status: { label: s.label, tone: s.tone },
            direction: "debit",
            support: { booking_id: b.id, ...(b.payment_id ? { payment_id: b.payment_id } : {}) },
          };
        });
        const fromWallet: Row[] = walletTx
          .filter((t) => t.type !== "debit")
          .map((t) => ({
            id: t.id,
            reference: t.payment_id ?? t.id,
            label: t.type === "topup" ? "Wallet top-up" : "Wallet refund",
            amount: t.amount,
            date: t.created_at,
            sortAt: t.created_at,
            status: { label: "Completed", tone: "paid" as const },
            direction: "credit" as const,
            support: t.payment_id ? { payment_id: t.payment_id } : null,
          }));
        const merged = [...fromBookings, ...fromWallet].sort(
          (a, b) => new Date(b.sortAt).getTime() - new Date(a.sortAt).getTime(),
        );
        setRows(merged);
        setError(null);
      })
      .catch((e) => setError(loadErrorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  const load = useCallback(() => Promise.all([loadActivity(), loadWallet()]), [loadActivity, loadWallet]);
  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  return (
    <Screen onRefresh={load}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Booking payments</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.mdg }}>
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
          <Text variant="caption" style={{ color: semantic.colors.textInverseMuted }}>
            Pay for bookings instantly. Top-ups are club credit and can&apos;t be withdrawn.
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
                    <Text
                      variant="meta"
                      style={{ fontWeight: "700", color: topupAmount === amt ? semantic.colors.textOnGold : semantic.colors.textInverse }}
                    >
                      {formatNaira(amt)}
                    </Text>
                  </Pressable>
                ))}
              </View>
              <OtherTopupAmount amount={topupAmount} onChange={setTopupAmount} />
              {topupError ? (
                <Text variant="caption" style={{ color: "#FFD9A0" }}>{topupError}</Text>
              ) : null}
              <View style={{ flexDirection: "row", gap: spacing.mdg }}>
                <Button
                  tone="ghost"
                  label="Cancel"
                  onPress={() => reset()}
                  style={{ flex: 1 }}
                />
                <Button
                  label="Add funds"
                  loading={topupBusy}
                  disabled={!topupAmount}
                  onPress={() => void confirmTopup()}
                  style={{ flex: 1 }}
                />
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

        <Text variant="label" style={{ color: semantic.colors.text }}>Recent activity</Text>
        <Text variant="caption" tone="textMuted">
          Green fees from your tee-time bookings. Refunds and membership charges aren&apos;t shown here yet.
        </Text>
        {loading ? (
          <Text variant="body" tone="textMuted">Loading transactions…</Text>
        ) : (
          <LoadState
            loading={false}
            error={error}
            errorTitle="Couldn't load your activity"
            onRetry={() => {
              setLoading(true);
              setError(null);
              void loadActivity();
            }}
            empty={rows.length === 0}
            emptyState={
              <EmptyState
                icon={ReceiptText}
                title="No transactions yet"
                hint="Your payments will show here."
                action={{ label: "Book a round", onPress: () => router.push("/player/book") }}
              />
            }
          >
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
            {rows.slice(0, 8).map((r, i) => {
              const credit = r.direction === "credit";
              return (
                <View key={r.id} style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}>
                  <View style={{ width: 40, height: 40, borderRadius: radius.full, backgroundColor: credit ? semantic.colors.brandSoft : semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                    {credit ? (
                      <ArrowDownLeft size={16} strokeWidth={2.6} color={semantic.colors.brand} />
                    ) : (
                      <ArrowUpRight size={16} strokeWidth={2.6} color={semantic.colors.textMuted} />
                    )}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{r.label}</Text>
                    <Text variant="caption" tone="textMuted">{dateLabel(r.date)} · {r.reference}</Text>
                    {r.support ? (
                      <Pressable
                        accessibilityRole="link"
                        hitSlop={6}
                        onPress={() => router.push(`/player/support-new?${new URLSearchParams({ ...r.support, category: "payment" }).toString()}` as never)}
                        style={{ alignSelf: "flex-start", marginTop: 2 }}
                      >
                        <Text variant="meta" tone="textMuted" style={{ textDecorationLine: "underline" }}>Report a problem</Text>
                      </Pressable>
                    ) : null}
                  </View>
                  <View style={{ alignItems: "flex-end", gap: 4 }}>
                    <Text font="display" style={{ fontSize: 14, fontWeight: "800", color: credit ? semantic.colors.brand : semantic.colors.text }}>
                      {credit ? "+" : "−"}{formatNaira(r.amount)}
                    </Text>
                    <Chip tone={r.status.tone} label={r.status.label} />
                  </View>
                </View>
              );
            })}
          </View>
          </LoadState>
        )}
      </View>
    </Screen>
  );
}
