import {
  Image,
  View,
  type ImageSourcePropType,
  type ImageStyle,
  type StyleProp,
} from "react-native";
import { radius, semantic } from "@tyb/tokens";
import { Text } from "../primitives/Text";

export interface BrandMarkProps {
  /** Optional logo image (e.g. the TYB logo). Falls back to the gold "T". */
  source?: ImageSourcePropType;
  size?: number;
  style?: StyleProp<ImageStyle>;
}

/**
 * TYB brand mark. When a logo image is provided it renders the image rounded;
 * otherwise it renders the signature gold "T" tile. Screens pass the logo from
 * `@tyb/mobile/assets` via the app-level `BrandLogo` component.
 */
export function BrandMark({ source, size = 44, style }: BrandMarkProps) {
  if (source) {
    return (
      <Image
        source={source}
        style={[{ width: size, height: size, borderRadius: radius.xl }, style]}
        resizeMode="contain"
      />
    );
  }
  return (
    <View
      style={[
        {
          width: size,
          height: size,
          borderRadius: radius.xl,
          backgroundColor: semantic.colors.accent,
          alignItems: "center",
          justifyContent: "center",
        },
        style,
      ]}
    >
      <Text font="display" style={{ color: semantic.colors.textOnGold, fontSize: size * 0.42, fontWeight: "800" }}>
        T
      </Text>
    </View>
  );
}
