import { dialog } from "@tyb/ui-native";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import {
  clearLocalScoreEdit,
  clearPendingRoundCompletion,
  clearPendingScoreSaveIfUnchanged,
  getActiveRound,
  getPendingRoundCompletions,
  getPendingScoreSaves,
  queuePendingRoundCompletion,
} from "./store";

/**
 * App-level flush of the offline score queue (see `queuePendingScoreSave`).
 * Lives outside any screen so queued scores still reach the backend when the
 * golfer has navigated away from live scoring (or reopened the app on the
 * home screen). Mounted once via <ScoreSyncBootstrap /> in the root layout.
 */

/** A 4xx (other than auth/timeout/rate-limit) is the server refusing the
 *  score — e.g. the round is locked or the booking was cancelled. Retrying
 *  will never succeed, so the entry is dropped instead of retried forever. */
export function isPermanentScoreRejection(err: unknown): boolean {
  const status = (err as { response?: { status?: number } })?.response?.status;
  return status != null && status >= 400 && status < 500 && ![401, 408, 429].includes(status);
}

let flushing: Promise<void> | null = null;

/** Retry every queued score once. Re-entrant calls share the in-flight run. */
export function flushPendingScoreSaves(): Promise<void> {
  flushing ??= runFlush().finally(() => {
    flushing = null;
  });
  return flushing;
}

async function runFlush(): Promise<void> {
  await flushQueuedScores();
  await flushPendingCompletions();
}

const hasQueuedScoresFor = (roundId: string) => getPendingScoreSaves().some((p) => p.roundId === roundId);

/** Complete every round whose completion was queued offline — but only once
 *  all of that round's queued scores have reached the server, since
 *  completing locks the round and would reject them. */
async function flushPendingCompletions(): Promise<void> {
  for (const roundId of [...getPendingRoundCompletions()]) {
    if (hasQueuedScoresFor(roundId)) continue; // scores first; retried next run
    try {
      await client().completeRound(roundId);
      clearPendingRoundCompletion(roundId);
    } catch (err) {
      // Refused for good (e.g. already completed elsewhere) — stop retrying.
      if (isPermanentScoreRejection(err)) clearPendingRoundCompletion(roundId);
      // Otherwise still offline/failing — keep it for the next run.
    }
  }
}

export type RoundCompletionOutcome =
  | { status: "completed" }
  /** Couldn't reach the server; queued for the sync service to retry. */
  | { status: "queued" }
  /** Couldn't reach the server and `queueOnFailure` was false. */
  | { status: "offline" }
  /** The server refused to complete it (won't succeed on retry). */
  | { status: "rejected"; message: string };

/**
 * Complete a round on the server. Callers should have already awaited the
 * final hole's score save. When the round still has offline-queued scores,
 * or the request fails for a transient reason, the completion is either
 * queued for the sync service to retry after those scores flush
 * (`queueOnFailure`, the last-hole path) or reported as "offline" so the
 * caller can keep the round active.
 */
export async function completeRoundOrQueue(
  roundId: string,
  { queueOnFailure }: { queueOnFailure: boolean },
): Promise<RoundCompletionOutcome> {
  const queueOrOffline = (): RoundCompletionOutcome => {
    if (!queueOnFailure) return { status: "offline" };
    queuePendingRoundCompletion(roundId);
    return { status: "queued" };
  };
  if (hasQueuedScoresFor(roundId)) {
    // Give the queue a chance to drain right now (we may be back online).
    // Shares any flush already in flight, so nothing is sent twice.
    const wasQueued = getPendingRoundCompletions().includes(roundId);
    await flushPendingScoreSaves();
    if (wasQueued && !getPendingRoundCompletions().includes(roundId)) return { status: "completed" };
    if (hasQueuedScoresFor(roundId)) return queueOrOffline();
  }
  try {
    await client().completeRound(roundId);
    clearPendingRoundCompletion(roundId);
    return { status: "completed" };
  } catch (err) {
    if (isPermanentScoreRejection(err)) {
      clearPendingRoundCompletion(roundId);
      return { status: "rejected", message: serverErrorMessage(err) ?? "The server couldn't complete this round." };
    }
    return queueOrOffline();
  }
}

async function flushQueuedScores(): Promise<void> {
  const snapshot = [...getPendingScoreSaves()];
  if (snapshot.length === 0) return;
  let rejectionMessage: string | null = null;
  for (const p of snapshot) {
    try {
      await client().recordScores(p.roundId, [{ account_id: p.accountId, hole_number: p.holeNumber, strokes: p.strokes }]);
      clearPendingScoreSaveIfUnchanged(p);
      if (getActiveRound()?.id === p.roundId) clearLocalScoreEdit(p.accountId, p.holeNumber);
    } catch (err) {
      if (isPermanentScoreRejection(err)) {
        clearPendingScoreSaveIfUnchanged(p);
        if (getActiveRound()?.id === p.roundId) clearLocalScoreEdit(p.accountId, p.holeNumber);
        rejectionMessage ??= serverErrorMessage(err) ?? "The server rejected a score that was saved offline.";
      }
      // Anything else: still offline/failing — leave queued for the next run.
    }
  }
  // One dialog per flush, however many queued entries were rejected.
  if (rejectionMessage) dialog.alert("Score not saved", rejectionMessage);
}
