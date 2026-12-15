import React, { useEffect, useRef, useState } from "react";
import { ActivityIndicator, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Check, User } from "lucide-react-native";
import { formatNaira } from "@tyb/config";
import {
  BackButton, Button, Field, ListRow, Pressable, Screen, Text, backButtonSize, screenTitleStyle,
} from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { MemberPayOptions, MemberSearchResult } from "@tyb/api-client";
import { client } from "../../lib/client";
import { usePayForMember } from "../../lib/use-pay-for-member";
import { serverErrorMessage } from "../../lib/errors";

/**
 * Pay another member's annual subscription. Designed for an older audience: big
 * text and touch targets, one clear step at a time (find a member → choose the
 * year(s) → pay), and a large, obvious "Choose a different member" button at the
 * bottom rather than a tiny link.
 */
export default function PayForMemberScreen() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<MemberSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [member, setMember] = useState<MemberSearchResult | null>(null);
  const [options, setOptions] = useState<MemberPayOptions | null>(null);
  const [loadingOptions, setLoadingOptions] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const debounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  const { pay, paying } = usePayForMember(() => router.back());

  useEffect(() => {
    if (member) return; // stop searching once a member is chosen
    const q = query.trim();
    if (debounce.current) clearTimeout(debounce.current);
    if (q.length < 2) {
      setResults([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    debounce.current = setTimeout(() => {
      void (async () => {
        try {
          const found = await client().searchMembers(q);
          setResults(Array.isArray(found) ? found : []);
        } catch {
          setResults([]);
        } finally {
          setSearching(false);
        }
      })();
    }, 350);
    return () => {
      if (debounce.current) clearTimeout(debounce.current);
    };
  }, [query, member]);

  const selectMember = (m: MemberSearchResult) => {
    setMember(m);
    setResults([]);
    setOptions(null);
    setSelected([]);
    setError(null);
    setLoadingOptions(true);
    void (async () => {
      try {
        const opts = await client().getMemberPayOptions(m.account_id);
        setOptions(opts);
        setSelected(
          opts.default_year != null && opts.payable_years.includes(opts.default_year)
            ? [opts.default_year]
            : opts.payable_years.slice(0, 1),
        );
      } catch (e) {
        setError(serverErrorMessage(e) ?? "Couldn't load this member's subscription.");
      } finally {
        setLoadingOptions(false);
      }
    })();
  };

  const toggleYear = (y: number) =>
    setSelected((s) => (s.includes(y) ? s.filter((x) => x !== y) : [...s, y].sort((a, b) => a - b)));

  const reset = () => {
    setMember(null);
    setOptions(null);
    setSelected([]);
    setError(null);
    setQuery("");
  };

  const fee = options?.annual_fee ?? 0;
  const total = fee * selected.length;

  return (
    <Screen>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton
            arrow
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/membership"))}
          />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>
            Pay for a member
          </Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView
        contentContainerStyle={{
          paddingHorizontal: spacing.xl,
          paddingTop: spacing.xl3,
          paddingBottom: spacing.xl5,
          gap: spacing.xl,
        }}
        keyboardShouldPersistTaps="handled"
      >
        {!member ? (
          <View style={{ gap: spacing.lg }}>
            <Text variant="heading" style={{ color: semantic.colors.text }}>
              Who are you paying for?
            </Text>
            <Text variant="body" tone="textMuted" style={{ lineHeight: 22 }}>
              Search for the member by their name or membership number, then tap them.
            </Text>
            <Field
              label="Member name or number"
              value={query}
              onChangeText={setQuery}
              placeholder="e.g. Ada Obi or TYB/0123"
              autoCorrect={false}
              autoFocus
              returnKeyType="search"
            />
            {searching ? (
              <View style={{ paddingVertical: spacing.lg, alignItems: "center" }}>
                <ActivityIndicator color={semantic.colors.brand} />
              </View>
            ) : null}
            <View style={{ gap: spacing.smd }}>
              {results.map((m) => (
                <ListRow
                  key={m.account_id}
                  icon={User}
                  iconTone="brand"
                  title={m.name}
                  meta={m.membership_number ?? undefined}
                  chevron
                  onPress={() => selectMember(m)}
                  accessibilityLabel={`Pay for ${m.name}${m.membership_number ? `, ${m.membership_number}` : ""}`}
                />
              ))}
              {!searching && query.trim().length >= 2 && results.length === 0 ? (
                <Text variant="body" tone="textMuted">No members match “{query.trim()}”.</Text>
              ) : null}
            </View>
          </View>
        ) : (
          <View style={{ gap: spacing.xl }}>
            {/* Selected member */}
            <View
              style={{
                flexDirection: "row",
                alignItems: "center",
                gap: spacing.lg,
                padding: spacing.lgx,
                borderRadius: radius.xl,
                backgroundColor: semantic.colors.surface,
                borderWidth: 1,
                borderColor: semantic.colors.borderLight,
              }}
            >
              <View
                style={{
                  width: 52,
                  height: 52,
                  borderRadius: radius.full,
                  backgroundColor: semantic.colors.brandSoft,
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <User size={26} strokeWidth={2.4} color={semantic.colors.brand} />
              </View>
              <View style={{ flex: 1, gap: spacing.xs / 2 }}>
                <Text variant="eyebrow" tone="textMuted">PAYING FOR</Text>
                <Text variant="heading" style={{ color: semantic.colors.text }} numberOfLines={2}>
                  {member.name}
                </Text>
                {member.membership_number ? (
                  <Text variant="body" tone="textMuted">{member.membership_number}</Text>
                ) : null}
              </View>
            </View>

            {loadingOptions ? (
              <View style={{ paddingVertical: spacing.lg, alignItems: "center" }}>
                <ActivityIndicator color={semantic.colors.brand} />
              </View>
            ) : null}
            {error ? (
              <Text variant="body" style={{ color: semantic.colors.danger }}>{error}</Text>
            ) : null}

            {options && !options.can_pay ? (
              <Text variant="body" tone="textMuted" style={{ lineHeight: 22 }}>
                {options.reason ?? "This member can't be paid for right now."}
              </Text>
            ) : null}

            {options && options.can_pay ? (
              <>
                <View style={{ gap: spacing.mdg }}>
                  <Text variant="heading" style={{ color: semantic.colors.text }}>
                    {options.outstanding_years.length > 0
                      ? "Which year(s) would you like to pay?"
                      : "Pay for this year"}
                  </Text>
                  {options.outstanding_years.length > 0 ? (
                    <Text variant="body" tone="textMuted">Tap each year you want to cover.</Text>
                  ) : null}
                </View>

                <View style={{ gap: spacing.smd }}>
                  {options.payable_years.map((y) => {
                    const on = selected.includes(y);
                    const arrears = options.outstanding_years.includes(y);
                    return (
                      <Pressable
                        key={y}
                        accessibilityRole="checkbox"
                        accessibilityState={{ checked: on }}
                        accessibilityLabel={`${y}${arrears ? ", unpaid" : ""}`}
                        onPress={() => toggleYear(y)}
                        style={{
                          flexDirection: "row",
                          alignItems: "center",
                          justifyContent: "space-between",
                          paddingVertical: spacing.lg,
                          paddingHorizontal: spacing.lgx,
                          borderRadius: radius.xl,
                          backgroundColor: on ? semantic.colors.brand : semantic.colors.surface,
                          borderWidth: 2,
                          borderColor: on ? semantic.colors.brand : semantic.colors.borderLight,
                        }}
                      >
                        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                          <Text
                            variant="heading"
                            style={{ color: on ? semantic.colors.textInverse : semantic.colors.text }}
                          >
                            {y}
                          </Text>
                          {arrears ? (
                            <View
                              style={{
                                paddingHorizontal: spacing.smd,
                                paddingVertical: spacing.xs / 2,
                                borderRadius: radius.full,
                                backgroundColor: on ? semantic.colors.inverseGlass : semantic.colors.dangerSoft,
                              }}
                            >
                              <Text
                                variant="caption"
                                style={{
                                  fontWeight: "700",
                                  color: on ? semantic.colors.textInverse : semantic.colors.danger,
                                }}
                              >
                                Unpaid
                              </Text>
                            </View>
                          ) : null}
                        </View>
                        <View
                          style={{
                            width: 28,
                            height: 28,
                            borderRadius: radius.full,
                            alignItems: "center",
                            justifyContent: "center",
                            backgroundColor: on ? semantic.colors.textInverse : "transparent",
                            borderWidth: on ? 0 : 2,
                            borderColor: semantic.colors.borderLight,
                          }}
                        >
                          {on ? <Check size={18} strokeWidth={3} color={semantic.colors.brand} /> : null}
                        </View>
                      </Pressable>
                    );
                  })}
                </View>

                {/* Total */}
                <View
                  style={{
                    flexDirection: "row",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: spacing.lgx,
                    borderRadius: radius.xl,
                    backgroundColor: semantic.colors.brandSoft,
                  }}
                >
                  <View style={{ gap: spacing.xs / 2 }}>
                    <Text variant="eyebrow" tone="textMuted">TOTAL</Text>
                    <Text variant="body" tone="textMuted">
                      {selected.length} year{selected.length === 1 ? "" : "s"} × {formatNaira(fee)}
                    </Text>
                  </View>
                  <Text variant="display" style={{ color: semantic.colors.brand }}>{formatNaira(total)}</Text>
                </View>

                <Button
                  tone="brand"
                  label={`Pay ${formatNaira(total)}`}
                  loading={paying}
                  disabled={selected.length === 0 || paying}
                  onPress={() => pay(member.account_id, selected, total, member.name)}
                />
                <Text variant="caption" tone="textMuted" style={{ textAlign: "center", lineHeight: 18 }}>
                  Paid by card, bank transfer or USSD. {member.name.split(" ")[0]} is credited and notified once it clears.
                </Text>
              </>
            ) : null}

            {/* Big, obvious way back to the member picker — at the bottom. */}
            <Button
              tone="outline"
              label="Choose a different member"
              disabled={paying}
              onPress={reset}
            />
          </View>
        )}
      </ScrollView>
    </Screen>
  );
}
