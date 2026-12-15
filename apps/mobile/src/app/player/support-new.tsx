import React, { useEffect, useMemo, useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { X } from "lucide-react-native";
import { Button, Chip, Field, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Booking } from "@tyb/schema";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { dateLabel } from "../../features/player/home-data";
import { bookingDisplayStatus } from "../../features/booking/status";
import { formatTeeTime } from "../../lib/club-time";
import { FormAlert } from "../../components/form-alert";
import { LinkedBookingCard } from "../../features/support/linked-booking-card";
import {
  SUPPORT_CATEGORIES,
  SUPPORT_MESSAGE_MAX,
  SUPPORT_SUBJECT_MAX,
  createSupportRequest,
  isSupportCategory,
  supportErrorMessage,
  supportRequestRoute,
  type SupportCategory,
} from "../../lib/support";

export default function NewSupportRequestScreen() {
  const params = useLocalSearchParams<{ booking_id?: string; payment_id?: string; category?: string }>();
  const [category, setCategory] = useState<SupportCategory | null>(isSupportCategory(params.category) ? params.category : null);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [bookingId, setBookingId] = useState<string | null>(params.booking_id || null);
  const [paymentId, setPaymentId] = useState<string | null>(params.payment_id || null);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    client()
      .getMyBookings(undefined, "all")
      .then((list) => setBookings(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);

  // A payment opened from Transactions may belong to a booking; show that booking.
  const linked = useMemo(
    () => bookings.find((b) => (bookingId ? b.id === bookingId : paymentId ? b.payment_id === paymentId : false)) ?? null,
    [bookings, bookingId, paymentId],
  );
  const recent = useMemo(
    () => [...bookings].sort((a, b) => String(b.tee_date ?? b.booking_date).localeCompare(String(a.tee_date ?? a.booking_date))).slice(0, 4),
    [bookings],
  );

  const trimmed = message.trim();
  const canSubmit = category != null && trimmed.length > 0 && !busy;

  async function submit() {
    if (!category) {
      setError("Choose what your request is about.");
      return;
    }
    if (!trimmed) {
      setError("Tell the club what happened.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await createSupportRequest({
        category,
        message: trimmed,
        ...(subject.trim() ? { subject: subject.trim() } : {}),
        ...(bookingId ? { booking_id: bookingId } : {}),
        ...(paymentId ? { payment_id: paymentId } : {}),
      });
      if (created.id) router.replace(supportRequestRoute(created.id) as never);
      else router.replace("/player/support" as never);
    } catch (e) {
      setError(supportErrorMessage(e) ?? `Couldn't send your request. ${describeError(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll={false}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>New request</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl3 }}>
          <View style={{ gap: spacing.mdg }}>
            <Text variant="eyebrow" tone="textMuted">What's it about?</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd }}>
              {SUPPORT_CATEGORIES.map((c) => {
                const selected = category === c.value;
                return (
                  <Pressable
                    key={c.value}
                    accessibilityRole="button"
                    accessibilityState={{ selected }}
                    onPress={() => setCategory(c.value)}
                    style={{
                      paddingHorizontal: spacing.lgx,
                      paddingVertical: spacing.smd,
                      borderRadius: radius.full,
                      borderWidth: 1,
                      borderColor: selected ? semantic.colors.brand : semantic.colors.borderLight,
                      backgroundColor: selected ? semantic.colors.brand : semantic.colors.surface,
                    }}
                  >
                    <Text variant="meta" style={{ fontWeight: "700", color: selected ? semantic.colors.textInverse : semantic.colors.text }}>{c.label}</Text>
                  </Pressable>
                );
              })}
            </View>
          </View>

          <View style={{ gap: spacing.mdg }}>
            <Text variant="eyebrow" tone="textMuted">Booking (optional)</Text>
            {linked ? (
              <LinkedBookingCard
                booking={{ ...linked, status: bookingDisplayStatus(linked) }}
                onRemove={() => {
                  setBookingId(null);
                  setPaymentId(null);
                }}
              />
            ) : bookingId || paymentId ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                <Text variant="body" style={{ flex: 1, color: semantic.colors.text }}>
                  {bookingId ? "Linked to your booking" : "Linked to your payment"}
                </Text>
                <Pressable accessibilityRole="button" accessibilityLabel="Remove link" onPress={() => { setBookingId(null); setPaymentId(null); }} hitSlop={8}>
                  <X size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
                </Pressable>
              </View>
            ) : recent.length > 0 ? (
              <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
                {recent.map((b, i) => {
                  const s = bookingDisplayStatus(b);
                  const time = formatTeeTime(b.tee_time);
                  return (
                    <Pressable
                      key={b.id}
                      accessibilityRole="button"
                      onPress={() => setBookingId(b.id)}
                      style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}
                    >
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>
                          {dateLabel(b.tee_date ?? b.booking_date)}{time ? ` · ${time}` : ""}
                        </Text>
                        <Text variant="caption" tone="textMuted">{b.booking_reference}</Text>
                      </View>
                      <Chip tone={s.tone} label={s.label} />
                    </Pressable>
                  );
                })}
              </View>
            ) : (
              <Text variant="caption" tone="textMuted">No bookings to link.</Text>
            )}
          </View>

          <Field
            label="Subject (optional)"
            value={subject}
            onChangeText={setSubject}
            placeholder="A short summary"
            maxLength={SUPPORT_SUBJECT_MAX}
          />

          <View>
            <Field
              label="Message"
              value={message}
              onChangeText={(t) => {
                setMessage(t);
                if (error) setError(null);
              }}
              placeholder="Tell the club what happened and what you'd like them to do"
              multiline
              maxLength={SUPPORT_MESSAGE_MAX}
              style={{ minHeight: 120, textAlignVertical: "top" }}
            />
            <Text variant="meta" tone="textMuted" style={{ alignSelf: "flex-end", marginTop: spacing.xs }}>
              {message.length}/{SUPPORT_MESSAGE_MAX}
            </Text>
          </View>

          {error ? <FormAlert message={error} /> : null}

          <Button label="Send request" loading={busy} disabled={!canSubmit} onPress={() => void submit()} />
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}
