import { ArrowLeft, ChevronLeft } from "lucide-react-native";
import { radius, semantic, shadows } from "@tyb/tokens";
import { PressableScale } from "./PressableScale";
import { isUiRevamp } from "../ui-mode";

/**
 * The one back button for screen headers, with a "Go back" label for screen
 * readers. New look (feature flag `ui_revamp`): a 40 pt white circle with a
 * soft shadow and a clear chevron. Otherwise the earlier 36 pt outlined circle
 * (`arrow` picks the arrow icon some screens used).
 */
export function BackButton({
  onPress,
  label = "Go back",
  arrow = false,
}: {
  onPress: () => void;
  label?: string;
  arrow?: boolean;
}) {
  const revamp = isUiRevamp();
  const Icon = !revamp && arrow ? ArrowLeft : ChevronLeft;
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      pressScale={revamp ? 0.92 : undefined}
      style={{
        width: revamp ? 40 : 36,
        height: revamp ? 40 : 36,
        borderRadius: radius.full,
        backgroundColor: semantic.colors.surface,
        borderWidth: 1,
        borderColor: semantic.colors.borderLight,
        alignItems: "center",
        justifyContent: "center",
        ...(revamp
          ? {
              shadowColor: shadows.cardSoft.color,
              shadowOffset: shadows.cardSoft.offset,
              shadowOpacity: 1,
              shadowRadius: shadows.cardSoft.radius,
              elevation: shadows.cardSoft.elevation,
            }
          : null),
      }}
    >
      <Icon size={revamp ? 20 : 16} strokeWidth={revamp ? 2.4 : 2.8} color={semantic.colors.text} />
    </PressableScale>
  );
}
