import { BrandMark } from "@tyb/ui-native";
import type { ImageSourcePropType } from "react-native";
import type { BrandMarkProps } from "@tyb/ui-native";

import logo from "../../assets/images/logo.png";

/** TYB brand identity — single source of truth for copy used across the app. */
export const brand = {
  name: "TYB Golf",
  fullName: "TYB International Golf Resort & Country Club",
  tagline: "Modern Nigerian Golf.",
  line: "Play smarter. Book your next round. Track your game. Grow your stats.",
} as const;

export const brandLogo: ImageSourcePropType = logo;

/** App-wide brand mark (the TYB logo). Use everywhere a logo is needed. */
export function BrandLogo(props: Omit<BrandMarkProps, "source">) {
  return <BrandMark source={brandLogo} {...props} />;
}
