import { useEffect, useState } from "react";
import { View } from "react-native";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "../primitives/Text";
import { Button } from "../primitives/Button";
import { Dialog } from "./Dialog";
import { flushPendingDialogAction, resolveDialog, subscribeDialogs, type DialogRequest, type DialogTone } from "./dialog-store";

const TONES: Record<DialogTone, { Icon: typeof Info; fg: string; bg: string }> = {
  info: { Icon: Info, fg: semantic.colors.brand, bg: semantic.colors.brandSoft },
  success: { Icon: CheckCircle2, fg: semantic.colors.brand, bg: semantic.colors.brandSoft },
  warning: { Icon: AlertTriangle, fg: semantic.colors.accentStrong, bg: semantic.colors.accentSoft },
  danger: { Icon: XCircle, fg: semantic.colors.danger, bg: semantic.colors.dangerSoft },
};

/** Renders `dialog.alert(...)` requests one at a time. Mount once at the root. */
export function DialogHost() {
  const [queue, setQueue] = useState<DialogRequest[]>([]);
  // Keep the last request around while the dialog animates out.
  const [shown, setShown] = useState<DialogRequest | null>(null);
  useEffect(() => subscribeDialogs(setQueue), []);

  const current = queue[0] ?? null;
  if (current && current.id !== shown?.id) setShown(current);

  const req = current ?? shown;
  if (!req) return null;

  const cancelButton = req.buttons.find((b) => b.style === "cancel");
  const cancelable = req.options.cancelable !== false;
  const tone = req.options.tone ? TONES[req.options.tone] : null;
  // Primary action last (rightmost / bottom), cancel first — platform habit.
  const ordered = [...req.buttons].sort((a, b) => (a.style === "cancel" ? -1 : 0) - (b.style === "cancel" ? -1 : 0));
  const stacked = ordered.length > 2 || ordered.some((b) => b.text.length > 14);

  return (
    <Dialog
      visible={Boolean(current)}
      onDismiss={cancelable ? () => resolveDialog(req.id, cancelButton) : undefined}
      onClosed={flushPendingDialogAction}
      accessibilityLabel={req.title}
    >
      {tone ? (
        <View
          style={{
            width: 44,
            height: 44,
            borderRadius: radius.full,
            backgroundColor: tone.bg,
            alignItems: "center",
            justifyContent: "center",
            marginBottom: spacing.lg,
          }}
        >
          <tone.Icon size={22} strokeWidth={2.4} color={tone.fg} />
        </View>
      ) : null}
      <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text }}>
        {req.title}
      </Text>
      {req.message ? (
        <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, lineHeight: 20 }}>
          {req.message}
        </Text>
      ) : null}
      <View style={{ flexDirection: stacked ? "column-reverse" : "row", gap: spacing.mdg, marginTop: spacing.xl }}>
        {ordered.map((b, i) => (
          <Button
            key={`${b.text}-${i}`}
            label={b.text}
            size="md"
            tone={b.style === "cancel" ? "ghost" : b.style === "destructive" ? "danger" : "brand"}
            style={stacked ? undefined : { flex: 1 }}
            onPress={() => resolveDialog(req.id, b)}
          />
        ))}
      </View>
    </Dialog>
  );
}
