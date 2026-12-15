import React, { useCallback, useEffect, useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, RefreshControl, ScrollView, TextInput, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { LifeBuoy, Send } from "lucide-react-native";
import { Chip, EmptyState, Pressable, Screen, Text, inputTextStyle, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import { describeError } from "../../lib/errors";
import { ErrorState, LoadingState, loadErrorMessage } from "../../components/load-state";
import { FormAlert } from "../../components/form-alert";
import { LinkedBookingCard } from "../../features/support/linked-booking-card";
import {
  SUPPORT_CATEGORIES,
  SUPPORT_MESSAGE_MAX,
  getSupportRequest,
  messageTimeLabel,
  replyToSupportRequest,
  supportStatusChip,
  type SupportMessage,
  type SupportRequest,
} from "../../lib/support";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

function Bubble({ m }: { m: SupportMessage }) {
  const mine = m.author_role === "golfer";
  return (
    <View style={{ alignItems: mine ? "flex-end" : "flex-start" }}>
      <View
        style={{
          maxWidth: "85%",
          borderRadius: radius.xl,
          borderBottomRightRadius: mine ? radius.sm : radius.xl,
          borderBottomLeftRadius: mine ? radius.xl : radius.sm,
          backgroundColor: mine ? semantic.colors.brand : semantic.colors.surface,
          borderWidth: mine ? 0 : 1,
          borderColor: semantic.colors.borderLight,
          paddingHorizontal: spacing.lgx,
          paddingVertical: spacing.mdg,
        }}
      >
        <Text variant="body" style={{ color: mine ? semantic.colors.textInverse : semantic.colors.text }}>{m.body}</Text>
      </View>
      <Text variant="meta" tone="textMuted" style={{ marginTop: 4 }}>
        {[mine ? "You" : m.author_name || "The club", messageTimeLabel(m.created_at)].filter(Boolean).join(" · ")}
      </Text>
    </View>
  );
}

export default function SupportRequestScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [request, setRequest] = useState<SupportRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const scrollRef = useRef<ScrollView>(null);
  const insets = useSafeAreaInsets();

  const load = useCallback(async (isRefresh = false) => {
    if (!id) {
      setLoading(false);
      return;
    }
    if (isRefresh) setRefreshing(true);
    try {
      setRequest(await getSupportRequest(id));
      setLoadError(null);
    } catch (e) {
      const status = (e as { response?: { status?: number } } | null)?.response?.status;
      setLoadError(status === 404 ? null : loadErrorMessage(e));
      if (status === 404) setRequest(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  async function send() {
    const body = reply.trim();
    if (!id || !body || sending) return;
    setSending(true);
    setSendError(null);
    try {
      await replyToSupportRequest(id, body);
      setReply("");
      await load();
      setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 50);
    } catch (e) {
      setSendError(`Couldn't send your message. ${describeError(e)}`);
    } finally {
      setSending(false);
    }
  }

  const chip = request ? supportStatusChip(request.status) : null;
  const reopens = request?.status === "resolved" || request?.status === "closed";
  const categoryLabel = request ? SUPPORT_CATEGORIES.find((c) => c.value === request.category)?.label : null;
  // Older requests may lack a first message row; fall back to the request body.
  const thread: SupportMessage[] = request
    ? request.messages.length > 0
      ? request.messages
      : request.message
        ? [{ id: "initial", author_role: "golfer", author_name: null, body: request.message, created_at: request.created_at }]
        : []
    : [];

  return (
    <Screen scroll={false}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => (router.canGoBack() ? router.back() : router.replace("/player/support" as never))} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>{request?.reference || "Support request"}</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView
          ref={scrollRef}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl3, paddingBottom: spacing.xl3, gap: spacing.xl }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} tintColor={semantic.colors.brand} />}
        >
          {loading ? (
            <LoadingState />
          ) : !request && loadError ? (
            <ErrorState
              title="Couldn't load this request"
              message={loadError}
              onRetry={() => {
                setLoading(true);
                void load();
              }}
            />
          ) : !request ? (
            <EmptyState
              icon={LifeBuoy}
              title="Request not found"
              action={{ label: "Back to Help & support", tone: "outline", onPress: () => router.replace("/player/support" as never) }}
            />
          ) : (
            <>
              <View style={{ gap: spacing.smd }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                  {chip ? <Chip tone={chip.tone} label={chip.label} /> : null}
                  {categoryLabel ? <Text variant="meta" tone="textMuted">{categoryLabel}</Text> : null}
                </View>
                <Text variant="heading" style={{ color: semantic.colors.text }}>{request.subject || "Support request"}</Text>
              </View>

              {request.booking ? (
                <LinkedBookingCard booking={request.booking} />
              ) : request.payment ? (
                <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                    Payment{request.payment.amount != null ? ` · ${formatNaira(request.payment.amount)}` : ""}
                  </Text>
                  {request.payment.reference ? <Text variant="caption" tone="textMuted">{request.payment.reference}</Text> : null}
                </View>
              ) : null}

              <View style={{ gap: spacing.lgx }}>
                {thread.map((m) => (
                  <Bubble key={m.id} m={m} />
                ))}
              </View>
            </>
          )}
        </ScrollView>

        {request ? (
          <View style={{ borderTopWidth: 1, borderTopColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, paddingHorizontal: spacing.xl, paddingTop: spacing.mdg, paddingBottom: spacing.mdg + insets.bottom, gap: spacing.smd }}>
            {reopens ? (
              <Text variant="caption" tone="textMuted">
                This request is {request.status === "closed" ? "closed" : "resolved"}. Sending a message will reopen it.
              </Text>
            ) : null}
            {sendError ? <FormAlert message={sendError} /> : null}
            <View style={{ flexDirection: "row", alignItems: "flex-end", gap: spacing.mdg }}>
              <TextInput
                value={reply}
                onChangeText={setReply}
                placeholder="Write a message"
                placeholderTextColor={semantic.colors.textMuted}
                selectionColor={semantic.colors.brand}
                multiline
                maxLength={SUPPORT_MESSAGE_MAX}
                style={{
                  flex: 1,
                  maxHeight: 120,
                  borderRadius: radius.xl,
                  borderWidth: 1,
                  borderColor: semantic.colors.borderLight,
                  backgroundColor: semantic.colors.background,
                  paddingHorizontal: spacing.lgx,
                  paddingVertical: spacing.mdg,
                  ...inputTextStyle(14, 400),
                  color: semantic.colors.text,
                }}
              />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Send"
                disabled={!reply.trim() || sending}
                onPress={() => void send()}
                style={{ width: 44, height: 44, borderRadius: radius.full, backgroundColor: reply.trim() && !sending ? semantic.colors.brand : semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}
              >
                <Send size={16} strokeWidth={2.4} color={reply.trim() && !sending ? semantic.colors.textInverse : semantic.colors.textMuted} />
              </Pressable>
            </View>
          </View>
        ) : null}
      </KeyboardAvoidingView>
    </Screen>
  );
}
