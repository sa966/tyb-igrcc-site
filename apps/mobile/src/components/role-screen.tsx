import React from "react";
import { router, type Href } from "expo-router";
import { Screen } from "@tyb/ui-native";
import type { ScreenProps } from "@tyb/ui-native";
import type { WorkspaceId } from "@tyb/schema";

/** Tab id → route path, per workspace (mirrors ui-native TabBar tab sets). */
const TAB_ROUTES: Record<WorkspaceId, Record<string, string>> = {
  player: {
    home: "/player",
    book: "/player/book",
    play: "/player/play-setup",
    scoreboard: "/player/scoreboard",
    profile: "/player/profile",
  },
  starter: {
    tees: "/starter",
    checkin: "/starter/check-in",
    scan: "/starter/scan",
    walkins: "/starter/walk-ins",
    more: "/starter/more",
  },
  marshal: {
    find: "/marshal",
    tournaments: "/marshal/tournaments",
  },
};

export interface RoleScreenProps
  extends Omit<ScreenProps, "workspace" | "activeTab" | "onTabPress"> {
  workspace: WorkspaceId;
  activeTab: string;
}

/**
 * Screen shell for tabbed role workspaces. Renders the workspace TabBar and
 * routes tab presses to the matching route (replace so the back stack stays flat).
 */
export function RoleScreen({ workspace, activeTab, ...rest }: RoleScreenProps) {
  return (
    <Screen
      {...rest}
      workspace={workspace}
      activeTab={activeTab}
      onTabPress={(id) => {
        if (id === activeTab) return;
        const route = TAB_ROUTES[workspace]?.[id];
        if (route) router.replace(route as Href);
      }}
    />
  );
}
