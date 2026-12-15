import { View } from "react-native";
import { semantic, spacing } from "@tyb/tokens";
import type { AccountType } from "@tyb/schema";
import { Text } from "../primitives/Text";

/** Account role → colour role (atomic). */
export const ROLE_COLOR: Record<AccountType, string> = {
  member: semantic.colors.role.player,
  guest: semantic.colors.role.player,
  starter: semantic.colors.role.starter,
  marshal: semantic.colors.role.marshal,
  staff: semantic.colors.role.admin,
  authority: semantic.colors.role.admin,
  admin: semantic.colors.role.admin,
};

export interface RoleTagProps {
  role: AccountType;
  label?: string;
}

/** Account-role tag used in management/marshal contexts. */
export function RoleTag({ role, label }: RoleTagProps) {
  const color = ROLE_COLOR[role] ?? semantic.colors.role.player;
  return (
    <View
      style={{
        alignSelf: "flex-start",
        borderRadius: 999,
        borderWidth: 1,
        borderColor: color,
        paddingHorizontal: spacing.mdg,
        paddingVertical: spacing.xs,
        backgroundColor: "transparent",
      }}
    >
      <Text variant="caption" style={{ color, fontWeight: "700", textTransform: "capitalize" }}>
        {label ?? role}
      </Text>
    </View>
  );
}
