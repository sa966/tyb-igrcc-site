import { useEffect } from "react";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { needsGender, promptProfileCompletion } from "./store";

/** How long after landing on home before asking — lets the screen settle. */
const PROMPT_DELAY_MS = 900;

/**
 * Mounted in the player home: once per session, asks a golfer who still
 * needs a verified email, a confirmed handicap or a gender to complete their
 * profile (unless they snoozed it). Renders nothing itself — the pop-up is
 * drawn by <ProfileCompletionHost />.
 */
export function ProfileCompletionPrompt() {
  const { status, profile, biometricLockActive } = useAuth();
  const accountId = status === "signedIn" ? profile?.id ?? null : null;

  useEffect(() => {
    if (!accountId || biometricLockActive) return;
    let alive = true;
    const timer = setTimeout(() => {
      client()
        .getProfileCompletion()
        .then((s) => {
          if (!alive || !s.applicable) return;
          if (s.snoozed_until && new Date(s.snoozed_until).getTime() > Date.now()) return;
          if (s.needs_email || s.needs_handicap || needsGender(s)) promptProfileCompletion(accountId, s);
        })
        .catch(() => {
          // offline / older API — try again next time home mounts
        });
    }, PROMPT_DELAY_MS);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [accountId, biometricLockActive]);

  return null;
}
