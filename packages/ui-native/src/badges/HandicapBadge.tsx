import { View } from "react-native";
import { semantic, spacing } from "@tyb/tokens";
import type { HandicapGrade } from "@tyb/schema";
import { Text } from "../primitives/Text";

/** Handicap grade → colour role (atomic: never a raw hex). */
export const GRADE_COLOR: Record<HandicapGrade, string> = {
  A: semantic.colors.grade.a,
  B: semantic.colors.grade.b,
  C: semantic.colors.grade.c,
  D: semantic.colors.grade.d,
  E: semantic.colors.grade.e,
};

export interface HandicapBadgeProps {
  grade: HandicapGrade;
  index: number;
}

/** Compact handicap pill: grade letter + index, coloured by grade. */
export function HandicapBadge({ grade, index }: HandicapBadgeProps) {
  const color = GRADE_COLOR[grade];
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.smd,
        borderRadius: 999,
        backgroundColor: color,
        paddingHorizontal: spacing.mdg,
        paddingVertical: spacing.xs,
      }}
    >
      <Text
        font="display"
        variant="label"
        style={{ color: semantic.colors.textInverse, fontSize: 13, lineHeight: 15 }}
      >
        {grade}
      </Text>
      <Text
        variant="caption"
        font="display"
        style={{ color: "rgba(255,255,255,0.9)", fontWeight: "700" }}
      >
        {index.toFixed(1)}
      </Text>
    </View>
  );
}
