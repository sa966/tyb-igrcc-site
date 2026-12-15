import AsyncStorage from "@react-native-async-storage/async-storage";
import type { Achievement } from "@tyb/schema";
import { client } from "../../lib/client";

/**
 * Queue of achievement dialogs, shown one at a time by
 * <AchievementCelebrationHost />. "new" = a just-earned unlock (spin-in +
 * confetti); "view" = tapped on the profile shelf.
 */
export interface CelebrationItem {
  achievement: Achievement;
  mode: "new" | "view";
}

type Listener = (queue: CelebrationItem[]) => void;
let queue: CelebrationItem[] = [];
/** Bumped on reset so a check still in flight for a signed-out account
 *  can't enqueue its results afterwards. */
let sessionGeneration = 0;
const listeners = new Set<Listener>();
const emit = () => listeners.forEach((l) => l(queue));

export function subscribeCelebrations(listener: Listener): () => void {
  listeners.add(listener);
  listener(queue);
  return () => {
    listeners.delete(listener);
  };
}

export function showAchievement(achievement: Achievement, mode: CelebrationItem["mode"] = "view") {
  if (queue.some((q) => q.achievement.id === achievement.id)) return;
  queue = [...queue, { achievement, mode }];
  emit();
}

export function dismissCelebration(achievementId: string) {
  queue = queue.filter((q) => q.achievement.id !== achievementId);
  emit();
}

/** Sign-out / session-expiry reset: drop every queued dialog so the next
 *  account never sees the previous one's unlocks. */
export function resetCelebrations() {
  sessionGeneration += 1;
  queue = [];
  emit();
}

const seenKey = (accountId: string) => `tyb.achievements.seen.v1:${accountId}`;

async function readSeen(accountId: string): Promise<Set<string> | null> {
  try {
    const raw = await AsyncStorage.getItem(seenKey(accountId));
    return raw ? new Set(JSON.parse(raw) as string[]) : null;
  } catch {
    return null;
  }
}

async function writeSeen(accountId: string, ids: Set<string>) {
  await AsyncStorage.setItem(seenKey(accountId), JSON.stringify([...ids])).catch(() => {});
}

export async function markAchievementSeen(accountId: string, achievementId: string) {
  const seen = (await readSeen(accountId)) ?? new Set<string>();
  seen.add(achievementId);
  await writeSeen(accountId, seen);
}

let checking = false;

/**
 * Celebrate achievements earned since this device last looked. The first
 * check on a device only records what's already earned (no wall of
 * celebrations for old unlocks after an app update). Pass `list` when the
 * caller already fetched achievements, to skip a request.
 */
export async function checkForNewAchievements(accountId: string, list?: Achievement[]) {
  if (!accountId || checking) return;
  checking = true;
  const generation = sessionGeneration;
  try {
    const achievements = list ?? (await client().getAchievements()).achievements ?? [];
    const earned = achievements.filter((a) => a.earned);
    const seen = await readSeen(accountId);
    if (generation !== sessionGeneration) return;
    if (seen == null) {
      await writeSeen(accountId, new Set(earned.map((a) => a.id)));
      return;
    }
    earned
      .filter((a) => !seen.has(a.id))
      .sort((a, b) => Date.parse(a.earned_at ?? "") - Date.parse(b.earned_at ?? ""))
      .forEach((a) => showAchievement(a, "new"));
  } catch {
    // Offline or not signed in — try again next time.
  } finally {
    checking = false;
  }
}
