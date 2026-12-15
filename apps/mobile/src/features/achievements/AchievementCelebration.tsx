import React from "react";
import { Share, View } from "react-native";
import { Button, Dialog, Text, useReduceMotion } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Achievement } from "@tyb/schema";
import { AchievementBadge } from "./AchievementBadge";
import { Confetti } from "./Confetti";
import { QrCode } from "./QrCode";
import { tierFor } from "./tiers";
import { shareLinks } from "../../lib/app-links";

function earnedLabel(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ""
    : `Earned ${d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`;
}

/**
 * The achievement dialog: an interactive 2.5D badge (spins in with confetti
 * for a fresh unlock), what it's for, and a QR of the public verify link the
 * golfer can share or have scanned.
 */
export function AchievementCelebration({
  achievement,
  mode,
  visible,
  onClose,
}: {
  achievement: Achievement;
  mode: "new" | "view";
  visible: boolean;
  onClose: () => void;
}) {
  const reduceMotion = useReduceMotion();
  const fresh = mode === "new";
  const tier = tierFor(achievement);
  const earned = earnedLabel(achievement.earned_at);
  const shareUrl = achievement.share_code ? shareLinks.achievement(achievement.share_code) : achievement.share_url ?? undefined;

  const share = async () => {
    const line = fresh
      ? `I just unlocked “${achievement.name}” at TYB Golf.`
      : `My “${achievement.name}” achievement at TYB Golf`;
    try {
      await Share.share(
        shareUrl ? { message: `${line}\n${shareUrl}`, url: shareUrl, title: achievement.name } : { message: line, title: achievement.name },
      );
    } catch {
      // Share sheet dismissed / unavailable — nothing to do.
    }
  };

  return (
    <Dialog visible={visible} onDismiss={onClose} accessibilityLabel={`Achievement: ${achievement.name}`} style={{ alignItems: "center", overflow: "visible" }}>
      {fresh && !reduceMotion ? <Confetti fire={visible} /> : null}
      <Text variant="caption" style={{ color: tier.face[1], fontWeight: "800", letterSpacing: 1.4, textTransform: "uppercase" }}>
        {fresh ? "Achievement unlocked" : achievement.earned ? "Achievement" : "Locked achievement"}
      </Text>
      <View style={{ marginTop: spacing.lg }}>
        <AchievementBadge achievement={achievement} size={156} spinIn={fresh} interactive={achievement.earned} locked={!achievement.earned} />
      </View>
      <Text variant="display" accessibilityRole="header" style={{ marginTop: spacing.smd, textAlign: "center", color: semantic.colors.text }}>
        {achievement.name}
      </Text>
      {achievement.description ? (
        <Text variant="body" tone="textMuted" style={{ marginTop: spacing.xs, textAlign: "center" }}>
          {achievement.description}
        </Text>
      ) : null}
      {earned ? (
        <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>
          {earned}
        </Text>
      ) : null}

      {achievement.earned && achievement.share_qr && achievement.share_qr.length > 0 ? (
        <View
          style={{
            marginTop: spacing.lg,
            flexDirection: "row",
            alignItems: "center",
            gap: spacing.lgx,
            borderRadius: radius.xl,
            backgroundColor: semantic.colors.surfaceMuted,
            padding: spacing.mdg,
            alignSelf: "stretch",
          }}
        >
          <View style={{ borderRadius: radius.md, overflow: "hidden" }}>
            <QrCode rows={achievement.share_qr} size={84} />
          </View>
          <View style={{ flex: 1 }}>
            <Text variant="bodyStrong" style={{ color: semantic.colors.text }}>Scan to verify</Text>
            <Text variant="caption" tone="textMuted">
              Unique to you · {achievement.share_code}
            </Text>
          </View>
        </View>
      ) : null}

      <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.lg, alignSelf: "stretch" }}>
        <Button label="Done" tone="ghost" size="md" style={{ flex: 1 }} onPress={onClose} />
        {achievement.earned ? (
          <Button label="Share" size="md" style={{ flex: 1 }} onPress={() => void share()} />
        ) : null}
      </View>
    </Dialog>
  );
}
