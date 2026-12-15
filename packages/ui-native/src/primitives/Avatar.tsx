import { Image, View, type ImageSourcePropType } from "react-native";
import { radius, semantic } from "@tyb/tokens";
import { Text } from "./Text";

export interface AvatarProps {
  source?: ImageSourcePropType | string | null;
  /** Fallback initials when no image is available. */
  name?: string;
  size?: number;
  ringColor?: string;
  ringWidth?: number;
  tone?: "brand" | "gold";
}

/**
 * Round avatar with a fallback initials block. The TYB logo / default user
 * icon are handled at the app level; this component only renders identity.
 */
export function Avatar({
  source,
  name = "",
  size = 40,
  ringColor,
  ringWidth = 0,
  tone = "brand",
}: AvatarProps) {
  const initials = name
    .split(/\s+/)
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  const bg = tone === "gold" ? semantic.colors.accent : semantic.colors.brand;
  const fg = tone === "gold" ? semantic.colors.textOnGold : semantic.colors.textInverse;

  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: radius.full,
        backgroundColor: bg,
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
        borderWidth: ringWidth,
        borderColor: ringColor ?? "transparent",
      }}
    >
      {source ? (
        <Image
          source={typeof source === "string" ? { uri: source } : source}
          style={{ width: size, height: size }}
        />
      ) : (
        <Text
          font="display"
          variant="heading"
          style={{
            color: fg,
            fontSize: size * 0.4,
            lineHeight: size * 0.4 * 1.2,
          }}
        >
          {initials || "?"}
        </Text>
      )}
    </View>
  );
}
