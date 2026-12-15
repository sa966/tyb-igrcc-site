import { dialog } from "@tyb/ui-native";
import { flushPendingScoreSaves } from "./score-sync";
import { getPendingSyncCount } from "./store";

/**
 * Manual sign-out confirmation that protects offline scores. Tries one
 * flush of the offline queue first; if anything is still unsynced the
 * golfer is told it will be kept on this phone (the per-account queue
 * survives sign-out and replays when they sign back in), otherwise the
 * usual "are you sure" confirmation is shown. Resolves true to sign out.
 */
export async function confirmSignOut(): Promise<boolean> {
  try {
    await flushPendingScoreSaves();
  } catch {
    // flush failures are fine — whatever is left is counted below
  }
  const { scores, completions } = getPendingSyncCount();
  if (scores > 0 || completions > 0) {
    const what =
      scores > 0
        ? `You have ${scores} ${scores === 1 ? "score" : "scores"} not yet synced.`
        : `You have ${completions} ${completions === 1 ? "round completion" : "round completions"} not yet synced.`;
    return dialog.confirm({
      title: "Unsynced scores",
      message: `${what} They'll be kept on this phone and sync when you sign back in.`,
      confirmText: "Sign out",
      cancelText: "Cancel",
      destructive: true,
      tone: "warning",
    });
  }
  return dialog.confirm({
    title: "Sign out",
    message: "Are you sure you want to sign out?",
    confirmText: "Sign out",
    cancelText: "Cancel",
    destructive: true,
  });
}
