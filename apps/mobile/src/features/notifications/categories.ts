import {
  Award,
  CalendarCheck,
  Flag,
  Megaphone,
  Trophy,
  UserRound,
  type LucideIcon,
} from "lucide-react-native";
import { semantic } from "@tyb/tokens";
import type { AppNotification, NotificationCategoryKey } from "@tyb/schema";

export interface CategoryMeta {
  key: NotificationCategoryKey;
  label: string;
  icon: LucideIcon;
  /** Foreground (icon / dot). */
  color: string;
  /** Soft background behind the icon. */
  soft: string;
}

/** Display order everywhere (inbox chips, settings rows). */
export const CATEGORIES: CategoryMeta[] = [
  { key: "bookings", label: "Bookings", icon: CalendarCheck, color: semantic.colors.brand, soft: semantic.colors.brandSoft },
  { key: "rounds", label: "Rounds", icon: Flag, color: semantic.colors.brandStrong, soft: semantic.colors.brandSoft },
  { key: "tournaments", label: "Tournaments", icon: Trophy, color: semantic.colors.accentStrong, soft: semantic.colors.accentSoft },
  { key: "club_news", label: "Club news", icon: Megaphone, color: semantic.colors.accentStrong, soft: semantic.colors.accentSoft },
  { key: "achievements", label: "Achievements", icon: Award, color: semantic.colors.accentStrong, soft: semantic.colors.accentSoft },
  { key: "account", label: "Account", icon: UserRound, color: semantic.colors.textMuted, soft: semantic.colors.surfaceMuted },
];

const BY_KEY = new Map(CATEGORIES.map((c) => [c.key, c]));

/** Fallback for notifications sent before the backend stamped `category`. */
function categoryForType(type: string | undefined): NotificationCategoryKey {
  const t = (type ?? "").toLowerCase();
  if (t.startsWith("tournament_")) return "tournaments";
  if (t.startsWith("achievement")) return "achievements";
  if (t === "club_news" || t === "broadcast" || t === "system_maintenance") return "club_news";
  if (
    t.startsWith("tee_time") ||
    t.startsWith("booking") ||
    t === "payment_confirmed"
  ) {
    return "bookings";
  }
  if (
    t.startsWith("round_") ||
    t === "score_update" ||
    t === "live_score" ||
    t.startsWith("connection_")
  ) {
    return "rounds";
  }
  return "account";
}

export function categoryOf(n: Pick<AppNotification, "type" | "category">): CategoryMeta {
  const fromServer = n.category ? BY_KEY.get(n.category as NotificationCategoryKey) : undefined;
  return fromServer ?? BY_KEY.get(categoryForType(n.type))!;
}

export function categoryMeta(key: string): CategoryMeta | undefined {
  return BY_KEY.get(key as NotificationCategoryKey);
}

/** `data` arrives as a JSON string or an object. */
export function parseNotificationData(raw: AppNotification["data"] | undefined): Record<string, unknown> {
  if (!raw) return {};
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw) as unknown;
      return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  }
  return raw;
}
