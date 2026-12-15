import React, { useEffect, useState } from "react";
import { AppState } from "react-native";
import { useAuth } from "../../lib/auth-context";
import { useFeatureFlag } from "../../lib/feature-flags";
import { AchievementCelebration } from "./AchievementCelebration";
import {
  checkForNewAchievements,
  dismissCelebration,
  markAchievementSeen,
  subscribeCelebrations,
  type CelebrationItem,
} from "./celebrations";

/**
 * Shows queued achievement dialogs one at a time, and checks for new unlocks
 * when the app opens or comes back to the foreground. Mount once at the root.
 */
export function AchievementCelebrationHost() {
  const { profile, status, biometricLockActive } = useAuth();
  const achievementsOn = useFeatureFlag("achievements").enabled;
  // Nothing is checked or shown until a restored session has cleared the
  // biometric lock — celebrations must never paint over the lock screen.
  const accountId = status === "signedIn" && !biometricLockActive && achievementsOn ? profile?.id : undefined;
  const [queue, setQueue] = useState<CelebrationItem[]>([]);
  const [shown, setShown] = useState<CelebrationItem | null>(null);
  useEffect(() => subscribeCelebrations(setQueue), []);

  useEffect(() => {
    if (!accountId) return;
    void checkForNewAchievements(accountId);
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void checkForNewAchievements(accountId);
    });
    return () => sub.remove();
  }, [accountId]);

  const current = queue[0] ?? null;
  if (current && current.achievement.id !== shown?.achievement.id) setShown(current);
  const item = current ?? shown;
  if (!item || !accountId) return null;

  const close = () => {
    if (accountId && item.mode === "new") void markAchievementSeen(accountId, item.achievement.id);
    dismissCelebration(item.achievement.id);
  };

  return (
    <AchievementCelebration
      key={item.achievement.id}
      achievement={item.achievement}
      mode={item.mode}
      visible={Boolean(current)}
      onClose={close}
    />
  );
}
