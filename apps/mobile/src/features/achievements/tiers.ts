import { createElement } from "react";
import { Award, CalendarCheck, Eye, Flag, Flame, Target, TrendingUp, Trophy, type LucideIcon } from "lucide-react-native";
import type { Achievement } from "@tyb/schema";

/** `icon_name` values seeded in schema/05-seeds.sql → lucide icons. */
export const ACHIEVEMENT_ICONS: Record<string, LucideIcon> = {
  Flag,
  Target,
  Eye,
  Flame,
  CalendarCheck,
  Award,
  TrendingUp,
  Trophy,
};

export function achievementIcon(a: Pick<Achievement, "icon_name">): LucideIcon {
  return (a.icon_name && ACHIEVEMENT_ICONS[a.icon_name]) || Trophy;
}

/** The achievement's icon as an element (static lookup, not a component
 *  created per render). */
export function AchievementIcon({
  achievement,
  size,
  color,
  strokeWidth = 2.2,
  opacity,
}: {
  achievement: Pick<Achievement, "icon_name">;
  size: number;
  color: string;
  strokeWidth?: number;
  opacity?: number;
}) {
  return createElement(achievementIcon(achievement), { size, color, strokeWidth, style: opacity != null ? { opacity } : undefined });
}

export interface AchievementTier {
  label: string;
  /** Face gradient, light → deep. */
  face: [string, string];
  /** Rim gradient, bright edge → shadowed edge. */
  rim: [string, string];
  /** Icon / text colour on the face. */
  ink: string;
  /** Soft background for the badge grid tile. */
  soft: string;
}

const TIERS: Record<string, AchievementTier> = {
  milestone: { label: "Milestone", face: ["#3FA56C", "#0F4A2A"], rim: ["#B9E3C8", "#0B3A20"], ink: "#F1FBF4", soft: "#E3F2E8" },
  skill: { label: "Skill", face: ["#F0C569", "#A7761A"], rim: ["#FFF0C2", "#7A5510"], ink: "#FFFBEF", soft: "#FBF1D9" },
  legendary: { label: "Legendary", face: ["#9FB4C9", "#3A4D63"], rim: ["#F2F6FA", "#26364A"], ink: "#FFFFFF", soft: "#E7EDF3" },
};

/** The rarest unlocks get their own platinum tier; the rest follow category. */
const LEGENDARY_KEYS = new Set(["hole_in_one", "rounds_50"]);

export function tierFor(a: Pick<Achievement, "key" | "category">): AchievementTier {
  if (LEGENDARY_KEYS.has(a.key)) return TIERS.legendary;
  return TIERS[a.category ?? ""] ?? TIERS.milestone;
}
