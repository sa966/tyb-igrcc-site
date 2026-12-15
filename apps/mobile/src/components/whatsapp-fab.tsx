import React, { useEffect, useState } from "react";
import { Keyboard, Linking } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Pressable } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useFeatureFlag } from "../lib/feature-flags";
import { useRemoteConfig } from "../lib/remote-config";
import { WhatsAppIcon } from "./social-icons";

const WHATSAPP_GREEN = "#25D366";

/** Room screens leave under their content for the button. */
export const WHATSAPP_FAB_CLEARANCE = 64;

/** The club's WhatsApp digits when the button should show: the
 *  "whatsapp_support" feature flag is on and admin Settings has a number. */
export function useWhatsAppSupport(): string | null {
  const { supportWhatsapp } = useRemoteConfig();
  const { enabled } = useFeatureFlag("whatsapp_support");
  const digits = (supportWhatsapp ?? "").replace(/\D/g, "");
  return enabled && digits ? digits : null;
}

/** Floating "chat with the club on WhatsApp" button for the auth screens,
 *  bottom right; hidden while the keyboard is up so it never covers a field. */
export function WhatsAppFab({
  bottomOffset = spacing.xl,
  message = "Hi TYB Golf, I need help with my account.",
}: {
  /** Distance above the safe area, e.g. to clear a footer and tab bar. */
  bottomOffset?: number;
  message?: string;
} = {}) {
  const digits = useWhatsAppSupport();
  const insets = useSafeAreaInsets();
  const [keyboardOpen, setKeyboardOpen] = useState(false);

  useEffect(() => {
    const show = Keyboard.addListener("keyboardDidShow", () => setKeyboardOpen(true));
    const hide = Keyboard.addListener("keyboardDidHide", () => setKeyboardOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  if (!digits || keyboardOpen) return null;

  const text = encodeURIComponent(message);
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel="Chat with the club on WhatsApp"
      onPress={() => void Linking.openURL(`https://wa.me/${digits}?text=${text}`).catch(() => {})}
      style={{
        position: "absolute",
        right: spacing.xl,
        bottom: insets.bottom + bottomOffset,
        width: 56,
        height: 56,
        borderRadius: 28,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: WHATSAPP_GREEN,
        shadowColor: "#000",
        shadowOpacity: 0.35,
        shadowRadius: 10,
        shadowOffset: { width: 0, height: 4 },
        elevation: 8,
        zIndex: 20,
      }}
    >
      <WhatsAppIcon size={28} />
    </Pressable>
  );
}
