import React from "react";
import { View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import {
  CalendarDays,
  Flag,
  Home,
  ListChecks,
  MoreHorizontal,
  QrCode,
  Trophy,
  User,
  UserPlus,
} from "lucide-react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { isUiRevamp } from "../ui-mode";
import type { WorkspaceId } from "@tyb/schema";
import { Text } from "../primitives/Text";
import { PressableScale } from "../primitives/PressableScale";

export interface TabItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
}

const HomeIcon = Home;
const CalendarIcon = CalendarDays;
const FlagIcon = Flag;
const TrophyIcon = Trophy;
const UserIcon = User;
const QrCodeIcon = QrCode;
const UserPlusIcon = UserPlus;
const MoreIcon = MoreHorizontal;
const ListIcon = ListChecks;

const TAB_SETS: Record<WorkspaceId, TabItem[]> = {
  player: [
    { id: "home", label: "Home", icon: HomeIcon },
    { id: "book", label: "Book", icon: CalendarIcon },
    { id: "play", label: "Play", icon: FlagIcon },
    { id: "scoreboard", label: "Scoreboard", icon: TrophyIcon },
    { id: "profile", label: "Profile", icon: UserIcon },
  ],
  starter: [
    { id: "tees", label: "Tee Times", icon: CalendarIcon },
    { id: "checkin", label: "Check-In", icon: QrCodeIcon },
    { id: "scan", label: "Scan", icon: QrCodeIcon },
    { id: "walkins", label: "Walk-ins", icon: UserPlusIcon },
    { id: "more", label: "More", icon: MoreIcon },
  ],
  marshal: [
    { id: "find", label: "Rounds", icon: ListIcon },
    { id: "tournaments", label: "Tournaments", icon: TrophyIcon },
  ],
};

const ACTIVE_COLOR: Record<WorkspaceId, string> = {
  player: semantic.colors.brand,
  starter: semantic.colors.accentStrong,
  marshal: semantic.colors.role.marshal,
};

const INDICATOR_COLOR: Record<WorkspaceId, string> = {
  player: semantic.colors.brand,
  starter: semantic.colors.accent,
  marshal: semantic.colors.role.marshal,
};

export const CENTER_BUTTON_SIZE = 70;

/** Workspaces with a raised center action button, and which tab id it
 *  replaces. Only player and starter have one today. */
export const CENTER_TAB: Partial<Record<WorkspaceId, { id: string; label: [string, string]; gradient: [string, string, string] }>> = {
  player: { id: "play", label: ["Play", "Golf"], gradient: ["#2E8B57", "#1B5E3A", "#0D3B20"] },
  starter: { id: "scan", label: ["Scan", "QR"], gradient: ["#E0B355", "#C9962B", "#9A6F16"] },
};

export interface TabBarProps {
  workspace: WorkspaceId;
  active: string;
  onTabPress?: (id: string) => void;
}

function NormalTab({ item, isActive, workspace, onTabPress }: { item: TabItem; isActive: boolean; workspace: WorkspaceId; onTabPress?: (id: string) => void }) {
  const Icon = item.icon;
  return (
    <PressableScale
      accessibilityRole="tab"
      accessibilityLabel={item.label}
      pressScale={0.92}
      accessibilityState={{ selected: isActive }}
      onPress={() => {
        onTabPress?.(item.id);
      }}
      hitSlop={6}
      style={{ flex: 1, alignItems: "center", gap: spacing.xs }}
    >
      {isActive ? (
        <View
          style={{
            position: "absolute",
            top: -spacing.md,
            height: 3,
            width: spacing.xl5,
            borderRadius: radius.full,
            backgroundColor: INDICATOR_COLOR[workspace],
          }}
        />
      ) : null}
      <Icon size={isUiRevamp() ? 20 : 18} strokeWidth={isUiRevamp() ? 2.2 : 2.3} color={isActive ? ACTIVE_COLOR[workspace] : semantic.colors.textMuted} />
      <Text
        variant="caption"
        style={{
          color: isActive ? ACTIVE_COLOR[workspace] : semantic.colors.textMuted,
          // Readable tab labels (was 9.5): General Sans semibold at 10.5.
          fontSize: isUiRevamp() ? 10.5 : 9.5,
          fontWeight: isUiRevamp() ? "600" : "700",
        }}
      >
        {item.label}
      </Text>
    </PressableScale>
  );
}

function CenterActionButton({
  isActive,
  onPress,
  label,
  gradient,
  accessibilityLabel,
}: {
  isActive: boolean;
  onPress: () => void;
  label: [string, string];
  gradient: [string, string, string];
  accessibilityLabel: string;
}) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      pressScale={0.94}
      onPress={() => {
        onPress();
      }}
      hitSlop={12}
      style={{
        width: CENTER_BUTTON_SIZE,
        height: CENTER_BUTTON_SIZE,
        borderRadius: CENTER_BUTTON_SIZE / 2,
        overflow: "hidden",
        marginTop: -CENTER_BUTTON_SIZE / 3,
        shadowColor: gradient[1],
        shadowOffset: { width: 0, height: 4 },
        shadowOpacity: isActive ? 0.5 : 0.35,
        shadowRadius: 14,
        elevation: 8,
        borderWidth: 2,
        borderColor: "rgba(255,255,255,0.35)",
      }}
    >
      <LinearGradient
        colors={gradient}
        start={{ x: 0.5, y: 0 }}
        end={{ x: 0.5, y: 1 }}
        style={{ flex: 1, alignItems: "center", justifyContent: "center", borderRadius: CENTER_BUTTON_SIZE / 2 }}
      >
        {label.map((line) => (
          <Text
            key={line}
            variant="caption"
            style={{
              color: "#fff",
              fontSize: 14,
              fontWeight: "900",
              letterSpacing: 0.5,
              lineHeight: 16,
            }}
          >
            {line}
          </Text>
        ))}
      </LinearGradient>
    </PressableScale>
  );
}

/** Role-aware bottom tab bar (player / starter / marshal tab sets). */
export function TabBar({ workspace, active, onTabPress }: TabBarProps) {
  const items = TAB_SETS[workspace];
  const insets = useSafeAreaInsets();
  const centerConfig = CENTER_TAB[workspace];
  const centerIndex = centerConfig ? items.findIndex((i) => i.id === centerConfig.id) : -1;

  if (centerConfig && centerIndex >= 0) {
    const leftItems = items.slice(0, centerIndex);
    const rightItems = items.slice(centerIndex + 1);
    const centerItem = items[centerIndex];
    const isCenterActive = active === centerItem.id;

    return (
      <View
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          right: 0,
          borderTopWidth: 1,
          borderTopColor: semantic.colors.borderLight,
          backgroundColor: "rgba(255,255,255,0.95)",
          paddingTop: spacing.md,
          paddingBottom: spacing.md + insets.bottom,
        }}
      >
        <View style={{ flexDirection: "row", alignItems: "flex-start" }}>
          {leftItems.map((item) => (
            <NormalTab key={item.id} item={item} isActive={active === item.id} workspace={workspace} onTabPress={onTabPress} />
          ))}
          <View style={{ alignItems: "center", width: CENTER_BUTTON_SIZE + 8 }}>
            <CenterActionButton
              isActive={isCenterActive}
              onPress={() => onTabPress?.(centerItem.id)}
              label={centerConfig.label}
              gradient={centerConfig.gradient}
              accessibilityLabel={centerItem.label}
            />
          </View>
          {rightItems.map((item) => (
            <NormalTab key={item.id} item={item} isActive={active === item.id} workspace={workspace} onTabPress={onTabPress} />
          ))}
        </View>
      </View>
    );
  }

  return (
    <View
      style={{
        position: "absolute",
        bottom: 0,
        left: 0,
        right: 0,
        borderTopWidth: 1,
        borderTopColor: semantic.colors.borderLight,
        backgroundColor: "rgba(255,255,255,0.95)",
        paddingTop: spacing.md,
        paddingBottom: spacing.md + insets.bottom,
      }}
    >
      <View style={{ flexDirection: "row" }}>
        {items.map((item) => (
          <NormalTab key={item.id} item={item} isActive={active === item.id} workspace={workspace} onTabPress={onTabPress} />
        ))}
      </View>
    </View>
  );
}
