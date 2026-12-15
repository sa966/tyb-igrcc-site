import React from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { VideoView, useVideoPlayer } from "expo-video";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "@tyb/ui-native";
import { WHATSAPP_FAB_CLEARANCE, WhatsAppFab, useWhatsAppSupport } from "./whatsapp-fab";

const vid1 = require("../../assets/images/vid1.mp4");

interface AuthLayoutProps {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  const insets = useSafeAreaInsets();
  const fabClearance = useWhatsAppSupport() ? WHATSAPP_FAB_CLEARANCE : 0;
  const player = useVideoPlayer(vid1, (p) => {
    p.loop = true;
    p.muted = true;
    p.play();
  });

  return (
    <View style={styles.root}>
      <VideoView
        player={player}
        style={StyleSheet.absoluteFill}
        contentFit="cover"
        nativeControls={false}
      />

      <LinearGradient
        colors={["rgba(0,0,0,0.85)", "rgba(0,0,0,0.85)", "rgba(0,0,0,0.85)"]}
        style={StyleSheet.absoluteFill}
      />

      {/* Scrolls and avoids the keyboard so the submit button stays reachable
          on small phones (register step 1 / reset-password have 4-5 fields). */}
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView
        style={styles.flex}
        contentContainerStyle={[styles.content, { paddingTop: insets.top + spacing.xl, paddingBottom: insets.bottom + spacing.xl + fabClearance }]}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="interactive"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.header}>
          <Text
            variant="display"
            style={{
              color: "#fff",
              fontSize: 32,
              fontWeight: "800",
              lineHeight: 36,
            }}
          >
            {title}
          </Text>
          {subtitle ? (
            <Text
              variant="body"
              style={{
                color: "rgba(255,255,255,0.78)",
                marginTop: spacing.smd,
                fontWeight: "300",
              }}
            >
              {subtitle}
            </Text>
          ) : null}
        </View>

        <View style={styles.glassCard}>
          <View style={styles.glassInner}>
            {children}
          </View>
        </View>
      </ScrollView>
      </KeyboardAvoidingView>
      <WhatsAppFab />
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: "#000",
  },
  flex: {
    flex: 1,
  },
  content: {
    flexGrow: 1,
    paddingHorizontal: spacing.xl,
  },
  header: {
    marginBottom: spacing.xl,
  },
  glassCard: {
    borderRadius: radius.xl3,
    borderWidth: 1.5,
    borderColor: "rgba(255,255,255,0.2)",
    backgroundColor: "rgba(255,255,255,0.1)",
    overflow: "hidden",
  },
  glassInner: {
    padding: spacing.xl,
    gap: spacing.mdg,
  },
});
