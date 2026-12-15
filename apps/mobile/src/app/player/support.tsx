import React, { useCallback, useEffect, useState } from "react";
import { Linking, RefreshControl, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { ChevronRight, Inbox, Mail, MessageCircle, Phone, Plus } from "lucide-react-native";
import { Button, Chip, EmptyState, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useRemoteConfig } from "../../lib/remote-config";
import { LoadState, loadErrorMessage } from "../../components/load-state";
import { activityLabel, listSupportRequests, supportRequestRoute, supportStatusChip, type SupportRequest } from "../../lib/support";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

type IconType = React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;

function ContactRow({ icon: Icon, label, value, onPress, first }: { icon: IconType; label: string; value: string; onPress: () => void; first: boolean }) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: first ? 0 : 1, borderTopColor: semantic.colors.borderLight }}
    >
      <Icon size={16} strokeWidth={2.4} color={semantic.colors.brand} />
      <View style={{ flex: 1 }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 13 }}>{label}</Text>
        <Text variant="caption" tone="textMuted">{value}</Text>
      </View>
      <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
    </Pressable>
  );
}

export default function SupportScreen() {
  const { supportEmail, supportPhone, supportWhatsapp } = useRemoteConfig();
  const [requests, setRequests] = useState<SupportRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    try {
      setRequests(await listSupportRequests());
      setError(null);
    } catch (e) {
      setError(loadErrorMessage(e));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  const whatsappDigits = (supportWhatsapp ?? "").replace(/\D/g, "");
  const contacts: { key: string; icon: IconType; label: string; value: string; url: string }[] = [];
  if (supportEmail) contacts.push({ key: "email", icon: Mail, label: "Email", value: supportEmail, url: `mailto:${supportEmail}` });
  if (supportPhone) contacts.push({ key: "phone", icon: Phone, label: "Call", value: supportPhone, url: `tel:${supportPhone.replace(/[^\d+]/g, "")}` });
  if (whatsappDigits) contacts.push({ key: "whatsapp", icon: MessageCircle, label: "WhatsApp", value: supportWhatsapp ?? "", url: `https://wa.me/${whatsappDigits}` });

  return (
    <Screen scroll={false}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Help & support</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView
        contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl3 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} tintColor={semantic.colors.brand} />}
      >
        <View style={{ gap: spacing.mdg }}>
          <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Contact the club</Text>
          <Text variant="caption" tone="textMuted">
            Ask the club about a refund, booking or payment. We&apos;ll notify you when they reply.
          </Text>
          <Button label="New request" icon={Plus} onPress={() => router.push("/player/support-new" as never)} />
          {contacts.length > 0 ? (
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              {contacts.map((c, i) => (
                <ContactRow key={c.key} icon={c.icon} label={c.label} value={c.value} first={i === 0} onPress={() => void Linking.openURL(c.url).catch(() => {})} />
              ))}
            </View>
          ) : null}
        </View>

        <View style={{ gap: spacing.mdg }}>
          <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>My requests</Text>
          <LoadState
            loading={loading}
            error={error}
            errorTitle="Couldn't load your requests"
            onRetry={() => {
              setLoading(true);
              void load();
            }}
            empty={requests.length === 0}
            emptyState={<EmptyState icon={Inbox} compact title="No requests yet" hint="Requests you send to the club will appear here." />}
          >
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              {requests.map((r, i) => {
                const chip = supportStatusChip(r.status);
                return (
                  <Pressable
                    key={r.id}
                    accessibilityRole="button"
                    onPress={() => router.push(supportRequestRoute(r.id) as never)}
                    style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, padding: spacing.lgx, borderTopWidth: i === 0 ? 0 : 1, borderTopColor: semantic.colors.borderLight }}
                  >
                    <View style={{ flex: 1, gap: 2 }}>
                      <Text variant="body" numberOfLines={1} style={{ fontWeight: "700", color: semantic.colors.text }}>{r.subject || "Support request"}</Text>
                      <Text variant="caption" tone="textMuted">{r.reference} · {activityLabel(r.last_message_at)}</Text>
                    </View>
                    <Chip tone={chip.tone} label={chip.label} />
                  </Pressable>
                );
              })}
            </View>
          </LoadState>
        </View>
      </ScrollView>
    </Screen>
  );
}
