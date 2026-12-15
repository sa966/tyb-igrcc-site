import AsyncStorage from "@react-native-async-storage/async-storage";
import type { RoundScoreEntry } from "@tyb/schema";
import { client } from "../../lib/client";
import { errorText } from "../../lib/errors";

/**
 * Offline-first outbox for tournament scores.
 *
 * A tap writes the score here first (memory + AsyncStorage) and the screen
 * shows it at once; `flushScoreQueue` pushes it to the server whenever there
 * is a connection. The server upserts per (round, golfer, hole), so replaying
 * an entry is safe. Entries survive an app restart.
 */

const KEY = "tyb.marshal.score-queue.v1";
/** Scores per request, so one bad connection never carries a huge body. */
const BATCH = 40;

export interface QueuedScore {
  tournamentId: string;
  roundId: string;
  accountId: string;
  hole: number;
  strokes: number;
  /** Bumped on every edit; a flush only clears an entry still at the version it sent. */
  rev: number;
}

export interface FlushResult {
  /** Entries still waiting (offline, or the server was busy). */
  remaining: number;
  /** Set when the server refused something (permission, locked round). */
  rejected: string | null;
  /** True when the connection, not the data, stopped the flush. */
  offline: boolean;
}

const cellKey = (roundId: string, accountId: string, hole: number) => `${roundId}:${accountId}:${hole}`;

let items = new Map<string, QueuedScore>();
let loaded: Promise<void> | null = null;
let flushing: Promise<FlushResult> | null = null;
let revCounter = 0;
const listeners = new Set<() => void>();

function emit() {
  for (const l of listeners) l();
}

function persist() {
  void AsyncStorage.setItem(KEY, JSON.stringify([...items.values()])).catch(() => {});
}

/** Reads the stored outbox once per app run. */
export function loadScoreQueue(): Promise<void> {
  loaded ??= AsyncStorage.getItem(KEY)
    .then((raw) => {
      const stored: QueuedScore[] = raw ? JSON.parse(raw) : [];
      for (const q of stored) {
        const k = cellKey(q.roundId, q.accountId, q.hole);
        // Anything typed before the read finished is newer than the disk copy.
        if (!items.has(k)) items.set(k, { ...q, rev: ++revCounter });
      }
      emit();
    })
    .catch(() => {});
  return loaded;
}

export function subscribeScoreQueue(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Records a score (or removes the pending one when `strokes` is 0). */
export function queueScore(entry: Omit<QueuedScore, "rev">) {
  const k = cellKey(entry.roundId, entry.accountId, entry.hole);
  if (entry.strokes > 0) items.set(k, { ...entry, rev: ++revCounter });
  else items.delete(k);
  persist();
  emit();
}

/** Pending scores for one round, as `accountId -> hole -> strokes`. */
export function pendingForRound(roundId: string): Record<string, Record<number, number>> {
  const out: Record<string, Record<number, number>> = {};
  for (const q of items.values()) {
    if (q.roundId !== roundId) continue;
    (out[q.accountId] ??= {})[q.hole] = q.strokes;
  }
  return out;
}

export function pendingCountForRound(roundId: string): number {
  let n = 0;
  for (const q of items.values()) if (q.roundId === roundId) n++;
  return n;
}

function isRetryable(e: unknown): boolean {
  const err = e as { response?: { status?: number } } | null;
  const status = err?.response?.status;
  if (!status) return true; // no response: offline, DNS, timeout
  return status === 408 || status === 429 || status >= 500;
}

async function runFlush(roundId: string): Promise<FlushResult> {
  await loadScoreQueue();
  let rejected: string | null = null;
  let offline = false;
  const mine = [...items.values()].filter((q) => q.roundId === roundId);

  for (let i = 0; i < mine.length && !offline; i += BATCH) {
    const batch = mine.slice(i, i + BATCH);
    const scores: RoundScoreEntry[] = batch.map((q) => ({
      account_id: q.accountId,
      hole_number: q.hole,
      strokes: q.strokes,
    }));
    try {
      await client().submitTournamentScore(batch[0].tournamentId, roundId, scores);
      for (const q of batch) {
        const k = cellKey(q.roundId, q.accountId, q.hole);
        if (items.get(k)?.rev === q.rev) items.delete(k);
      }
    } catch (e) {
      if (isRetryable(e)) {
        offline = true;
      } else {
        // The server will never accept these as sent (not in scope, round locked):
        // drop them so one bad row can't jam every later save, and say why.
        rejected = errorText(e, "Some scores were not accepted.");
        for (const q of batch) {
          const k = cellKey(q.roundId, q.accountId, q.hole);
          if (items.get(k)?.rev === q.rev) items.delete(k);
        }
      }
    }
  }
  persist();
  emit();
  return { remaining: pendingCountForRound(roundId), rejected, offline };
}

/**
 * Sends everything pending for the round. Calls made while a flush is running
 * join it, then run once more so edits made mid-flight are not left behind.
 */
export function flushScoreQueue(roundId: string): Promise<FlushResult> {
  if (flushing) {
    return flushing.then(() => flushScoreQueue(roundId));
  }
  const run = runFlush(roundId).finally(() => {
    flushing = null;
  });
  flushing = run;
  return run;
}
