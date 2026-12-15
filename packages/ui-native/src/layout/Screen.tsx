import React from "react";
import {
  RefreshControl,
  ScrollView,
  StatusBar,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { semantic, spacing } from "@tyb/tokens";
import type { WorkspaceId } from "@tyb/schema";
import { TabBar, CENTER_TAB, CENTER_BUTTON_SIZE } from "./TabBar";

/** Height of the fixed TabBar (excluding the bottom safe-area inset). */
const TAB_BAR_HEIGHT = 50;

/** Bottom clearance the scroll body leaves for the floating tab bar. On
 *  `background="brand"` screens the body is a white sheet rendered over the
 *  brand (green) screen; without the body colour flowing through the scroll
 *  container, the green would show outside the sheet (below its bottom edge
 *  and in the tab-bar clearance) and read as a visible gap on scroll. */
const BODY_BOTTOM_CLEARANCE = 96;

/** Workspaces with a raised center tab button (see TabBar) poke that button
 *  up above the bar's own top edge — a footer that only clears
 *  TAB_BAR_HEIGHT still has its bottom slice sitting under the button,
 *  which both looks wrong and eats the tap (the button paints on top).
 *  Add a few px past the exact overlap for breathing room. */
const CENTER_BUTTON_OVERFLOW = Math.ceil(CENTER_BUTTON_SIZE / 3) + 8;

export interface ScreenProps {
  children: React.ReactNode;
  workspace?: WorkspaceId;
  activeTab?: string;
  /** Status bar icon brightness — 'dark' on light backgrounds, 'light' on dark. */
  statusBar?: "light" | "dark";
  banner?: React.ReactNode;
  footer?: React.ReactNode;
  overlay?: React.ReactNode;
  /** Screen background token role ('background' | 'brand'). */
  background?: "background" | "brand";
  scroll?: boolean;
  contentContainerStyle?: StyleProp<ViewStyle>;
  onTabPress?: (id: string) => void;
  /** Drop the tab bar (and its clearance) to give a focused screen, such as
   *  score entry, the full height. */
  hideTabBar?: boolean;
  /** Pull down to refresh (scrolling screens): reload the screen's data. */
  onRefresh?: () => unknown;
}

/**
 * App screen shell. Renders the status bar, an optional banner (sync state),
 * scrollable content, an optional footer (bottom action bar), an optional
 * workspace tab bar, and an optional overlay (bottom sheet / modal).
 */
export function Screen({
  children,
  workspace,
  activeTab,
  statusBar = "dark",
  banner,
  footer,
  overlay,
  background = "background",
  scroll = true,
  contentContainerStyle,
  onTabPress,
  hideTabBar,
  onRefresh,
}: ScreenProps) {
  const [refreshing, setRefreshing] = React.useState(false);
  const pullToRefresh = React.useCallback(async () => {
    if (!onRefresh) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  }, [onRefresh]);
  const bg = background === "brand" ? semantic.colors.brand : semantic.colors.background;
  // On `background="brand"` screens the whole screen is the brand (green)
  // colour, but the body is a white sheet the screens render on top. Flowing
  // the body colour through the scroll container means the white body runs
  // edge-to-edge below the green header — no brand green bleeding through at
  // the sheet's bottom edge, in the tab-bar clearance, or anywhere else as
  // the content scrolls.
  const bodyColor = background === "brand" ? semantic.colors.background : undefined;
  const insets = useSafeAreaInsets();
  const tabsWorkspace = hideTabBar ? undefined : workspace;
  const hasCenterTab = Boolean(tabsWorkspace && CENTER_TAB[tabsWorkspace]);
  const tabBarClearance = tabsWorkspace ? TAB_BAR_HEIGHT : 0;
  // The extra clearance a raised center tab button needs has to come from
  // the footer's OWN surface growing taller (its bordered/colored box
  // extending further down), not from blank padding tacked on outside it —
  // that blank strip sits in a different color than both the footer bar
  // and the tab bar it's meant to butt up against, reading as a gap
  // instead of the two surfaces merging into one continuous bar. The same
  // logic absorbs the bottom safe-area inset (and the tab-bar clearance)
  // into the footer's own surface, so a white action card always runs
  // flush to the bottom edge of the screen instead of floating above a
  // bare strip of the screen background.
  const footerNode = (() => {
    if (!footer || !React.isValidElement(footer)) return footer;
    const el = footer as React.ReactElement<{ style?: StyleProp<ViewStyle> }>;
    const existing = el.props.style;
    const existingBottom =
      existing && typeof existing === "object" && !Array.isArray(existing) && typeof existing.paddingBottom === "number"
        ? existing.paddingBottom
        : spacing.lg;
    const extra = (hasCenterTab ? CENTER_BUTTON_OVERFLOW : 0) + tabBarClearance + insets.bottom;
    return React.cloneElement(el, {
      // Last in the array so it always wins over whatever bottom padding
      // the screen itself set — this is additive to that, not a fallback.
      style: [existing, { paddingBottom: existingBottom + extra }],
    });
  })();
  return (
    <View style={{ flex: 1, backgroundColor: bg }}>
      <StatusBar
        barStyle={statusBar === "light" ? "light-content" : "dark-content"}
        backgroundColor={bg}
      />
      {/* The safe-area inset always renders as its own fixed (non-scrolling)
          spacer colored to match the header/status-bar `bg` — whether or not
          a banner fills it — so a screen with no banner (e.g. profile) never
          has that strip fall through to the ScrollView's cream body color. */}
      <View style={{ paddingTop: insets.top, backgroundColor: bg }}>{banner}</View>
      {scroll ? (
        <ScrollView
          refreshControl={
            onRefresh ? (
              <RefreshControl
                refreshing={refreshing}
                onRefresh={() => void pullToRefresh()}
                tintColor={background === "brand" ? semantic.colors.textInverse : semantic.colors.brand}
                colors={[semantic.colors.brand]}
              />
            ) : undefined
          }
          style={[{ flex: 1 }, bodyColor ? { backgroundColor: bodyColor } : null]}
          contentContainerStyle={[
            { flexGrow: 1, paddingBottom: tabsWorkspace ? BODY_BOTTOM_CLEARANCE : spacing.xl3 },
            bodyColor ? { backgroundColor: bodyColor } : null,
            contentContainerStyle,
          ]}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={{ flex: 1, backgroundColor: bodyColor }}>{children}</View>
      )}
      {footer ? (
        <View style={{ backgroundColor: semantic.colors.background }}>{footerNode}</View>
      ) : null}
      {tabsWorkspace && activeTab ? <TabBar workspace={tabsWorkspace} active={activeTab} onTabPress={onTabPress} /> : null}
      {overlay}
    </View>
  );
}

/** Bottom action bar (fixed footer above the tab bar). */
export function BottomAction({
  children,
  hint,
  style,
}: {
  children: React.ReactNode;
  hint?: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View
      style={[
        {
          borderTopWidth: 1,
          borderTopColor: semantic.colors.borderLight,
          backgroundColor: semantic.colors.surfaceScrim,
          paddingHorizontal: spacing.xl,
          paddingVertical: spacing.lg,
        },
        style,
      ]}
    >
      {hint ? (
        <View style={{ marginBottom: spacing.md, alignItems: "center" }}>
          {typeof hint === "string" ? (
            <TextMuted label={hint} />
          ) : (
            hint
          )}
        </View>
      ) : null}
      {children}
    </View>
  );
}

import { Text } from "../primitives/Text";

function TextMuted({ label }: { label: string }) {
  return (
    <Text variant="caption" style={{ color: semantic.colors.textMuted }}>
      {label}
    </Text>
  );
}
