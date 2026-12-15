import { View } from "react-native";
import { CloudOff, RefreshCw } from "lucide-react-native";
import { semantic, spacing } from "@tyb/tokens";
import type { SyncState } from "@tyb/schema";
import { Chip } from "../primitives/Chip";
import { Text } from "../primitives/Text";

export interface SyncBannerProps {
  state?: SyncState;
  queued?: number;
  /** On-brand (deep green) banner for hero screens. */
  onBrand?: boolean;
}

/** Connectivity banner shown when the device is offline / syncing. */
export function SyncBanner({ state = "online", queued = 0, onBrand = false }: SyncBannerProps) {
  if (state === "online" && queued === 0) return null;
  const bg = onBrand ? "rgba(255,255,255,0.08)" : semantic.colors.surfaceMuted;
  const fg = onBrand ? semantic.colors.textInverseMuted : semantic.colors.textMuted;

  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        justifyContent: "space-between",
        paddingHorizontal: spacing.xl,
        paddingVertical: spacing.smd,
        backgroundColor: bg,
      }}
    >
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
        {state === "offline" ? (
          <CloudOff size={13} strokeWidth={2.8} color={fg} />
        ) : (
          <RefreshCw size={13} strokeWidth={2.8} color={fg} />
        )}
        <Text variant="caption" style={{ color: fg }}>
          {state === "offline" ? "You're offline" : "Syncing…"}
        </Text>
      </View>
      {queued > 0 ? (
        <Chip tone="queued" label={`${queued} queued`} />
      ) : null}
    </View>
  );
}
