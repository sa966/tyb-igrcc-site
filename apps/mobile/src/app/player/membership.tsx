import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, View } from "react-native";
import { router, type Href } from "expo-router";
import { ChevronRight, Crown } from "lucide-react-native";
import { Button, Chip, Field, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import type { ChipTone } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { MembershipDetails, MembershipRenewal } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { dateLabel } from "../../features/player/home-data";
import { useMembershipRenewal } from "../../lib/use-membership-renewal";
import { serverErrorMessage } from "../../lib/errors";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** Color-codes a dues/membership status the same way golf_naija's reference
 *  screen does: green for paid/active, amber for pending/new, red for
 *  unpaid/cancelled/expired, grey for anything else. */
function statusTone(status: string | undefined): ChipTone {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "paid") return "paid";
  if (s === "pending" || s === "new") return "queued";
  if (s === "unpaid" || s === "cancelled" || s.startsWith("expired") || s === "inactive") return "danger";
  if (s.startsWith("upcoming")) return "queued";
  return "muted";
}

export default function MembershipScreen() {
  const { profile, refreshProfile } = useAuth();
  const [details, setDetails] = useState<MembershipDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  // `silent` (pull/auto refresh) keeps what's shown: no spinner, no error swap.
  const load = useCallback((silent = false) => {
    if (!profile?.id) return Promise.resolve();
    if (!silent) {
      setLoading(true);
      setError(false);
    }
    return client()
      .getMembershipDetails(profile.id)
      .then((d) => {
        setDetails(d);
        setError(false);
      })
      .catch(() => {
        if (!silent) setError(true);
      })
      .finally(() => setLoading(false));
  }, [profile?.id]);

  useEffect(() => {
    void load();
  }, [load]);
  const refresh = useCallback(() => load(true), [load]);
  useAutoRefresh(refresh);

  // A renewal changes the membership shown on the profile too.
  const onRenewed = useCallback(() => {
    void load();
    void refreshProfile();
  }, [load, refreshProfile]);
  const { renew, renewing } = useMembershipRenewal(onRenewed);
  const renewal = details?.renewal;

  // The row in force today (memberships run 1 Jan - 31 Dec); a renewal
  // booked for next year sorts first but isn't the current one.
  const current =
    details?.memberships?.find((m) => m.id === details.current_membership_id) ??
    details?.memberships?.[0];
  const currentLabel = current?.display_status ?? current?.status;
  // Same rows the Dues history screen lists.
  const historyCount = details?.memberships?.length ?? 0;
  const planName = current?.plan?.plan_name;
  const rawType = current?.plan?.membership_type?.trim();
  // Only when it says something the plan name doesn't ("Junior / junior").
  const typeLabel =
    rawType && !(planName ?? "").toLowerCase().includes(rawType.toLowerCase().replace(/[_-]+/g, " "))
      ? rawType.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
      : null;
  const currentYear = String(new Date().getFullYear());
  const currentYearStatus = details?.membershipStatus?.[currentYear];
  const benefits = benefitLines(current?.plan?.benefits);
  const duesUnpaid = currentYearStatus != null && !["active", "paid"].includes(currentYearStatus.toLowerCase());

  return (
    <Screen onRefresh={refresh}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Membership</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl3 }}>
        {!loading && !current && !profile?.membership_number ? (
          <ClaimMembershipCard
            onLinked={() => {
              void refreshProfile();
              void load();
            }}
          />
        ) : null}
        {loading ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <ActivityIndicator color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading membership…</Text>
          </View>
        ) : error || !details ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <Text variant="body" tone="textMuted">Couldn't load your membership right now.</Text>
          </View>
        ) : (
          <>
            <View style={{ borderRadius: radius.xl3, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                  <View style={{ width: 40, height: 40, borderRadius: radius.lg, backgroundColor: semantic.colors.accentSoft, alignItems: "center", justifyContent: "center" }}>
                    <Crown size={20} strokeWidth={2.5} color={semantic.colors.accentStrong} />
                  </View>
                  <View>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                      {current?.plan?.plan_name ?? "No plan on file"}
                    </Text>
                    {typeLabel ? (
                      <Text variant="caption" tone="textMuted">{typeLabel}</Text>
                    ) : null}
                  </View>
                </View>
                <Chip tone={statusTone(currentLabel)} label={currentLabel ?? "None"} />
              </View>

              <View style={{ borderTopWidth: 1, borderTopColor: semantic.colors.borderLight, paddingTop: spacing.mdg, gap: spacing.smd }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <Text variant="caption" tone="textMuted">Membership ID</Text>
                  <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.text }}>
                    {profile?.membership_number ?? "—"}
                  </Text>
                </View>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <Text variant="caption" tone="textMuted">Dues status ({currentYear})</Text>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                    <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.text, textTransform: "capitalize" }}>
                      {currentYearStatus ?? "No record"}
                    </Text>
                    {duesUnpaid && current?.plan?.final_price ? (
                      <Pressable accessibilityRole="button" onPress={() => router.push("/player/transactions")}>
                        <Text variant="caption" style={{ color: semantic.colors.brand, fontWeight: "700", textDecorationLine: "underline" }}>
                          Pay {formatNaira(current.plan.final_price)}
                        </Text>
                      </Pressable>
                    ) : null}
                  </View>
                </View>
                {details.account.joinedDate ? (
                  <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                    <Text variant="caption" tone="textMuted">Member since</Text>
                    <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.text }}>
                      {dateLabel(details.account.joinedDate)}
                    </Text>
                  </View>
                ) : null}
              </View>
            </View>

            {renewal ? <RenewalCard renewal={renewal} renewing={renewing} onRenew={() => renew(renewal)} /> : null}

            {renewal?.payments_enabled === false ? null : (
            <Pressable
              accessibilityRole="button"
              onPress={() => router.push("/player/pay-for-member" as unknown as Href)}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
            >
              <View style={{ flex: 1, paddingRight: spacing.mdg }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Pay for a member</Text>
                <Text variant="caption" tone="textMuted">Cover another member's annual subscription</Text>
              </View>
              <ChevronRight size={18} strokeWidth={2.6} color={semantic.colors.textMuted} />
            </Pressable>
            )}

            {benefits.length > 0 ? (
              <View style={{ gap: spacing.mdg }}>
                <Text variant="label" style={{ color: semantic.colors.text }}>Plan benefits</Text>
                <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.smd }}>
                  {benefits.map((line) => (
                    <Text key={line} variant="body" tone="textMuted" style={{ lineHeight: 20 }}>• {line}</Text>
                  ))}
                </View>
              </View>
            ) : null}

            {historyCount > 0 ? (
              <Pressable
                accessibilityRole="button"
                onPress={() => router.push("/player/membership-history")}
                style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
              >
                <View>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Dues history</Text>
                  <Text variant="caption" tone="textMuted">{historyCount} {historyCount === 1 ? "record" : "records"}</Text>
                </View>
                <ChevronRight size={18} strokeWidth={2.6} color={semantic.colors.textMuted} />
              </Pressable>
            ) : null}
          </>
        )}
      </ScrollView>
    </Screen>
  );
}

/** "Already a TYB club member?" for someone who signed up instead of
 *  activating their imported club record: links that record (and its
 *  membership) to this account. The code goes to the email on the club
 *  record; a record with no email is confirmed by the club instead. */
function ClaimMembershipCard({ onLinked }: { onLinked: () => void }) {
  const [tybid, setTybid] = useState("");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function request() {
    if (!tybid.trim()) {
      setError("Enter your Membership ID, e.g. TYB/K030.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await client().requestMembershipClaim(tybid.trim());
      if (res.status === "otp") setSentTo(res.message);
      else setDone(res.message);
    } catch (e) {
      setError(serverErrorMessage(e) ?? "We couldn't check that Membership ID. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      const res = await client().verifyMembershipClaim(tybid.trim(), code.trim());
      if (res?.status === "approval") {
        setDone(res.message ?? "The club will confirm it's you and link your membership.");
      } else {
        setDone("Your club membership is now linked to this account.");
        onLinked();
      }
    } catch (e) {
      setError(serverErrorMessage(e) ?? "That code didn't work. Check it and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.accent, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
      <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Already a TYB club member?</Text>
      {done ? (
        <Text variant="caption" tone="textMuted" style={{ lineHeight: 18 }}>{done}</Text>
      ) : sentTo ? (
        <>
          <Text variant="caption" tone="textMuted" style={{ lineHeight: 18 }}>{sentTo}</Text>
          <Field label="6-digit code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6} placeholder="123456" />
          {error ? <Text variant="caption" style={{ color: semantic.colors.danger }}>{error}</Text> : null}
          <Button tone="brand" label="Link my membership" loading={busy} disabled={busy || code.trim().length !== 6} onPress={verify} />
          <Pressable accessibilityRole="button" onPress={() => { setSentTo(null); setCode(""); setError(null); }} hitSlop={8} style={{ alignSelf: "center" }}>
            <Text variant="caption" style={{ color: semantic.colors.brand, fontWeight: "700" }}>Use a different Membership ID</Text>
          </Pressable>
        </>
      ) : (
        <>
          <Text variant="caption" tone="textMuted" style={{ lineHeight: 18 }}>
            Link your club membership to this account to get member prices. Enter the Membership ID on your club card.
          </Text>
          <Field label="Membership ID" value={tybid} onChangeText={setTybid} autoCapitalize="characters" autoCorrect={false} placeholder="TYB/K030" />
          {error ? <Text variant="caption" style={{ color: semantic.colors.danger }}>{error}</Text> : null}
          <Button tone="brand" label="Continue" loading={busy} disabled={busy} onPress={request} />
        </>
      )}
    </View>
  );
}

/** "Renew for <next year>" from 1 November, and where the renewal stands.
 *  Nothing renews automatically any more: each year is paid in the app. */
function RenewalCard({
  renewal,
  renewing,
  onRenew,
}: {
  renewal: MembershipRenewal;
  renewing: boolean;
  onRenew: () => void;
}) {
  if (renewal.status === "not_member") return null;
  const amount = renewal.amount != null ? Number(renewal.amount) : null;
  const opens = new Date(`${renewal.opens_on}T00:00:00`);
  const opensLabel = Number.isNaN(opens.getTime())
    ? "1 November"
    : opens.toLocaleDateString("en-GB", { day: "numeric", month: "long" });

  let tone: ChipTone = "muted";
  let chip = "";
  let body = "";
  switch (renewal.status) {
    case "renewed":
      tone = "paid";
      {
        // Older memberships ran 12 months from joining, so one may reach
        // into next year without covering all of it.
        const until = renewal.renewed_until ? new Date(`${renewal.renewed_until}T00:00:00`) : null;
        const partial = until && !Number.isNaN(until.getTime()) && until < new Date(renewal.year, 11, 31);
        chip = partial ? "Active" : "Paid";
        body = partial
          ? `Your membership runs until ${until.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.`
          : `You're a member for ${renewal.year}.`;
      }
      break;
    case "pending":
      tone = "queued";
      chip = "Payment pending";
      body = `We're waiting for your ${renewal.year} payment to clear. If you didn't finish paying, you can try again.`;
      break;
    case "available":
      tone = "queued";
      chip = "Open";
      body = `Your ${renewal.year} annual subscription is open.`;
      break;
    case "unavailable":
      tone = "danger";
      chip = "Contact the club";
      body = `Your current plan is no longer offered. Please contact the club about your ${renewal.year} annual subscription.`;
      break;
    default:
      chip = `Opens ${opensLabel}`;
      body = `Your ${renewal.year} annual subscription opens on ${opensLabel}. It isn't charged automatically — you'll pay it here and we'll remind you.`;
  }

  return (
    <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
          {renewal.year} annual subscription
        </Text>
        <Chip tone={tone} label={chip} />
      </View>
      <Text variant="caption" tone="textMuted" style={{ lineHeight: 18 }}>{body}</Text>
      {renewal.message ? (
        <View
          style={{
            borderRadius: radius.lg,
            padding: spacing.md,
            gap: 2,
            backgroundColor: renewal.deadline_passed ? semantic.colors.dangerSoft : semantic.colors.accentSoft,
          }}
        >
          <Text variant="label" style={{ color: renewal.deadline_passed ? semantic.colors.danger : semantic.colors.accentInk }}>
            {renewal.deadline_passed
              ? "Member tee-time prices have ended"
              : `Pay before ${renewal.deadline_label ?? "the deadline"}`}
          </Text>
          <Text variant="caption" style={{ color: semantic.colors.text, lineHeight: 18 }}>{renewal.message}</Text>
        </View>
      ) : null}
      {renewal.can_renew ? (
        <Button
          tone="brand"
          label={`Pay ${renewal.year} subscription${amount ? ` · ${formatNaira(amount)}` : ""}`}
          loading={renewing}
          disabled={renewing}
          onPress={onRenew}
        />
      ) : null}
    </View>
  );
}

/** `benefits` is JSONB: a key/value object from the admin (often `{}`), or a
 *  string / list on older rows. Flatten it to display lines; never render it raw. */
function benefitLines(value: unknown): string[] {
  const text = (v: unknown) => (typeof v === "string" || typeof v === "number" ? String(v).trim() : "");
  if (typeof value === "string") return value.trim() ? [value.trim()] : [];
  if (Array.isArray(value)) return value.map(text).filter(Boolean);
  if (value && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([key, v]) => {
        const label = key.replace(/_/g, " ");
        if (v === true) return label;
        const shown = text(v);
        return shown ? `${label}: ${shown}` : "";
      })
      .filter(Boolean);
  }
  return [];
}
