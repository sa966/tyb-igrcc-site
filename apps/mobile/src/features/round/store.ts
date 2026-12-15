import { useSyncExternalStore } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import type { HandicapGrade, ScoreEntryMode } from "@tyb/schema";
import { hasClubTimeArrived } from "../../lib/club-time";
import { gradeFor } from "../../lib/grade-for";

/**
 * Reactive in-memory active-round view model for the Play → LiveScoring →
 * Scoreboard flow. The round is created on the backend first (`createRound`);
 * this store only keeps the live entry state (strokes per hole) plus the hole
 * par/yards metadata read from the backend scorecard.
 *
 * Any mutation (score, hole, new round) notifies subscribers so screens using
 * `useActiveRound()` re-render in realtime — both for local edits and for
 * changes pushed from the paired watch / the live WebSocket channel.
 */

export interface RoundScoreRow {
  golferId: string;
  name: string;
  grade: HandicapGrade;
  avatar?: string;
  index: number;
  /** Strokes per hole; `null` = not played yet. */
  holes: (number | null)[];
  /** True once this player has been marked "withdrawn" — left mid-round or
   *  never actually present. Their already-entered scores are untouched,
   *  but remaining-hole gating (and the "entering for" tab set) skip them. */
  withdrawn?: boolean;
}

export interface RoundHoleMeta {
  par: number | null;
  yards: number | null;
}

/**
 * Hole par/yard metadata to show for a given hole-set selection. The backend
 * scorecard returns the whole course (18 holes); a 9-hole round only scores
 * *its* half. Front 9 → first half, Back 9 → second half, Full 18 → all.
 */
export function sliceHolesFor(holes: RoundHoleMeta[] | undefined, holeType: string | undefined): RoundHoleMeta[] | undefined {
  if (!holes || holes.length <= 9) return holes;
  const half = Math.floor(holes.length / 2);
  if (holeType === "front_9") return holes.slice(0, half);
  if (holeType === "back_9") return holes.slice(half);
  return holes;
}

export interface LiveRound {
  id: string;
  name: string;
  format: string;
  hole: number;
  par: number | null;
  yards: number | null;
  holes: RoundHoleMeta[];
  startedAt: string;
  /** The round's scheduled tee date/time from the backend (`Round.start_date`
   *  / `start_time`), when this round was booked for a specific slot rather
   *  than started ad-hoc from play-setup. `undefined` means "no scheduled
   *  tee time" — e.g. a round created and started immediately from
   *  play-setup — which live-scoring treats as always startable. */
  teeDate?: string;
  teeTime?: string;
  players: RoundScoreRow[];
  /** `round_settings.source` from the backend, e.g. "watch" when the round
   *  was started from the watch's on-device "New round" flow rather than
   *  the phone's play-setup screen. Drives the small watch badge shown
   *  alongside the round name. */
  source?: string;
  /** Who may record scores: "anyone" (default) or "scattered" (players
   *  record for each other, never themselves). Drives which player chips
   *  the scoring screen offers the signed-in user; the backend enforces
   *  the same rule server-side. */
  scoreEntryMode?: ScoreEntryMode;
  /** "stableford" when the round is scored on points (set by play-setup;
   *  rounds rebuilt from the backend learn it via useStablefordContext). */
  scoringFormat?: "stroke" | "stableford";
}

let round: LiveRound | null = null;

/**
 * The live round's strokes/hole state is deliberately in-memory only (it's a
 * write-through cache in front of `recordScores`, never the source of
 * truth). But if the app process is killed mid-round there was previously no
 * way back in short of the round-history list — this persists just the
 * round *id* so the home screen can detect "you were mid-round" on boot and
 * rebuild the live view from the backend (which already has every score
 * that was actually saved).
 */
const ACTIVE_ROUND_ID_KEY = "tyb.active_round_id";

function persistActiveRoundId(id: string | null) {
  if (id) {
    AsyncStorage.setItem(ACTIVE_ROUND_ID_KEY, id).catch(() => {});
  } else {
    AsyncStorage.removeItem(ACTIVE_ROUND_ID_KEY).catch(() => {});
  }
}

/** The round id persisted from the last `setActiveRound` call, if the
 *  in-memory store has since been cleared (e.g. app process was killed). */
export async function getPersistedActiveRoundId(): Promise<string | null> {
  if (round) return round.id;
  return AsyncStorage.getItem(ACTIVE_ROUND_ID_KEY).catch(() => null);
}

/**
 * Offline queue for score saves whose `recordScores` call failed (no
 * connection, request error). Persisted so a save that fails mid-round
 * survives an app kill and still gets retried once back online — the
 * app-level score sync service (features/round/score-sync.ts) flushes it.
 *
 * The queue is scoped to the signed-in account (`setScoreQueueOwner`): each
 * account's queue lives under its own storage key, so signing out and in as
 * someone else never replays the previous user's scores with the new
 * user's token.
 */
export interface PendingScoreSave {
  roundId: string;
  accountId: string;
  holeNumber: number;
  strokes: number;
  queuedAt: string;
}

/** Pre-account-scoping key; migrated into the first owner's queue. */
const LEGACY_PENDING_SCORE_SAVES_KEY = "tyb.pending_score_saves";
const pendingScoreSavesKey = (ownerId: string) => `tyb.pending_score_saves:${ownerId}`;
let pendingScoreSaves: PendingScoreSave[] = [];
let queueOwnerId: string | null = null;
let queueGeneration = 0;

const sameCell = (
  a: Pick<PendingScoreSave, "roundId" | "accountId" | "holeNumber">,
  b: Pick<PendingScoreSave, "roundId" | "accountId" | "holeNumber">,
) => a.roundId === b.roundId && a.accountId === b.accountId && a.holeNumber === b.holeNumber;

function parseQueue(raw: string | null): PendingScoreSave[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as PendingScoreSave[]) : [];
  } catch {
    return [];
  }
}

function persistPendingScoreSaves() {
  if (!queueOwnerId) return; // kept in memory until the owner is known
  AsyncStorage.setItem(pendingScoreSavesKey(queueOwnerId), JSON.stringify(pendingScoreSaves)).catch(() => {});
}

/**
 * Rounds whose completion couldn't reach the server (offline when the last
 * hole was finished). Persisted per account alongside the score queue; the
 * score sync service completes each one once that round's queued scores
 * have flushed (completing first would lock the round and reject them).
 */
const pendingCompletionsKey = (ownerId: string) => `tyb.pending_round_completions:${ownerId}`;
let pendingRoundCompletions: string[] = [];

function parseCompletions(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function persistPendingRoundCompletions() {
  if (!queueOwnerId) return;
  AsyncStorage.setItem(pendingCompletionsKey(queueOwnerId), JSON.stringify(pendingRoundCompletions)).catch(() => {});
}

export function queuePendingRoundCompletion(roundId: string) {
  if (pendingRoundCompletions.includes(roundId)) return;
  pendingRoundCompletions = [...pendingRoundCompletions, roundId];
  persistPendingRoundCompletions();
}

export function clearPendingRoundCompletion(roundId: string) {
  if (!pendingRoundCompletions.includes(roundId)) return;
  pendingRoundCompletions = pendingRoundCompletions.filter((id) => id !== roundId);
  persistPendingRoundCompletions();
}

export function getPendingRoundCompletions(): string[] {
  return pendingRoundCompletions;
}

/**
 * Bind the score queue to the signed-in account (null = signed out). Loads
 * that account's persisted queue and merges it with whatever is already in
 * memory — an in-memory entry is newer than a persisted one for the same
 * cell, so it wins — rather than replacing it.
 */
export async function setScoreQueueOwner(ownerId: string | null): Promise<void> {
  if (ownerId === queueOwnerId) return;
  const generation = ++queueGeneration;
  if (queueOwnerId && ownerId !== queueOwnerId) {
    // Switching accounts: the in-memory queue belongs to the previous owner
    // (already persisted under their key) — never carry it across.
    pendingScoreSaves = [];
    pendingRoundCompletions = [];
  }
  queueOwnerId = ownerId;
  if (!ownerId) return;
  const [ownRaw, legacyRaw, completionsRaw] = await Promise.all([
    AsyncStorage.getItem(pendingScoreSavesKey(ownerId)).catch(() => null),
    AsyncStorage.getItem(LEGACY_PENDING_SCORE_SAVES_KEY).catch(() => null),
    AsyncStorage.getItem(pendingCompletionsKey(ownerId)).catch(() => null),
  ]);
  if (generation !== queueGeneration) return; // owner changed again meanwhile
  const loaded = [...parseQueue(legacyRaw), ...parseQueue(ownRaw)];
  const merged: PendingScoreSave[] = [];
  for (const entry of [...loaded, ...pendingScoreSaves]) {
    const i = merged.findIndex((m) => sameCell(m, entry));
    if (i >= 0) merged[i] = entry;
    else merged.push(entry);
  }
  pendingScoreSaves = merged;
  persistPendingScoreSaves();
  pendingRoundCompletions = Array.from(new Set([...parseCompletions(completionsRaw), ...pendingRoundCompletions]));
  persistPendingRoundCompletions();
  if (legacyRaw != null) AsyncStorage.removeItem(LEGACY_PENDING_SCORE_SAVES_KEY).catch(() => {});
}

/** Queue a failed score save for retry. A later queue for the same
 *  (round, account, hole) replaces the earlier one — only the latest
 *  stroke count for that cell matters. */
export function queuePendingScoreSave(save: Omit<PendingScoreSave, "queuedAt">) {
  pendingScoreSaves = pendingScoreSaves.filter((p) => !sameCell(p, save));
  pendingScoreSaves.push({ ...save, queuedAt: new Date().toISOString() });
  persistPendingScoreSaves();
}

export function getPendingScoreSaves(): PendingScoreSave[] {
  return pendingScoreSaves;
}

/** True when a save for this cell is still waiting in the offline queue. */
export function hasPendingScoreSave(cell: Pick<PendingScoreSave, "roundId" | "accountId" | "holeNumber">): boolean {
  return pendingScoreSaves.some((p) => sameCell(p, cell));
}

export function clearPendingScoreSave(save: Pick<PendingScoreSave, "roundId" | "accountId" | "holeNumber">) {
  const next = pendingScoreSaves.filter((p) => !sameCell(p, save));
  if (next.length === pendingScoreSaves.length) return;
  pendingScoreSaves = next;
  persistPendingScoreSaves();
}

/** Drop a queued entry only if it is still exactly the one that was sent —
 *  a newer value queued for the same cell while the retry was in flight
 *  must survive. */
export function clearPendingScoreSaveIfUnchanged(save: PendingScoreSave) {
  const next = pendingScoreSaves.filter(
    (p) => !(sameCell(p, save) && p.strokes === save.strokes && p.queuedAt === save.queuedAt),
  );
  if (next.length === pendingScoreSaves.length) return;
  pendingScoreSaves = next;
  persistPendingScoreSaves();
}

/**
 * Cells (golferId + hole) edited on this device whose save hasn't been
 * confirmed yet. Remote round broadcasts never overwrite these — the local
 * value is newer than anything the server has broadcast — while every
 * other cell, including the hole currently being scored, follows the
 * server/watch/teammate value.
 */
const localEdits = new Set<string>();
const editKey = (golferId: string, hole: number) => `${golferId}:${hole}`;

export function markLocalScoreEdit(golferId: string, hole: number) {
  localEdits.add(editKey(golferId, hole));
}

export function clearLocalScoreEdit(golferId: string, hole: number) {
  localEdits.delete(editKey(golferId, hole));
}

/** True while this device still has score edits for `roundId` that the
 *  backend hasn't confirmed (in flight or queued offline). */
export function hasUnsavedLocalScores(roundId: string): boolean {
  return (round?.id === roundId && localEdits.size > 0) || pendingScoreSaves.some((p) => p.roundId === roundId);
}

type Listener = () => void;

let version = 0;
const listeners = new Set<Listener>();

/** Subscribe to active-round mutations. Returns an unsubscribe function. */
export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit() {
  version += 1;
  for (const listener of [...listeners]) listener();
}

/**
 * React hook that re-renders the caller whenever the active round mutates
 * (scores, hole changes, new round). Uses a version counter snapshot so
 * in-place mutations still trigger updates.
 */
export function useActiveRound(): LiveRound | null {
  useSyncExternalStore(subscribe, () => version);
  return round;
}

export function setActiveRound(r: LiveRound) {
  if (round?.id !== r.id) localEdits.clear();
  round = r;
  persistActiveRoundId(r.id);
  emit();
}

/**
 * Merge mutable metadata into the active round in place (e.g. after the user
 * edits round settings or renames the round) so every subscriber — the live
 * scoring header, score-entry gating — re-renders instantly instead of only
 * reflecting the change after the round is reopened.
 */
export function patchActiveRound(
  patch: Partial<Pick<LiveRound, "name" | "scoreEntryMode" | "format" | "holes" | "hole">>,
): void {
  if (!round) return;
  Object.assign(round, patch);
  // A hole/hole-set change also moves the par/yards the scoring panel shows
  // to the (new) current hole's values.
  if (patch.holes !== undefined || patch.hole !== undefined) applyHoleMeta(round);
  emit();
}

export function clearActiveRound() {
  round = null;
  localEdits.clear();
  persistActiveRoundId(null);
  emit();
}

/**
 * Sign-out / session-expiry reset: drops the active round and its persisted
 * id, and unbinds the offline score queue from the account *in memory only*.
 * The account's on-disk queues (unsynced score saves and queued round
 * completions) are deliberately kept: they belong to that account and replay
 * when it signs back in on this phone (`setScoreQueueOwner`). Deleting them
 * here used to silently lose scores entered offline.
 */
export async function resetRoundSession(): Promise<void> {
  // Make sure the latest in-memory state is on disk under the owner's key
  // before unbinding (persist is a no-op once the owner is cleared).
  persistPendingScoreSaves();
  persistPendingRoundCompletions();
  queueGeneration += 1;
  queueOwnerId = null;
  pendingScoreSaves = [];
  pendingRoundCompletions = [];
  round = null;
  localEdits.clear();
  emit();
  await AsyncStorage.removeItem(ACTIVE_ROUND_ID_KEY).catch(() => {});
}

/** Number of unsynced items (queued score saves + queued round completions)
 *  for the currently bound account. */
export function getPendingSyncCount(): { scores: number; completions: number } {
  return { scores: pendingScoreSaves.length, completions: pendingRoundCompletions.length };
}

/** The active round, or null when none has been created this session. */
export function getActiveRound(): LiveRound | null {
  return round;
}

export function updateHoleScore(golferId: string, hole: number, strokes: number | null) {
  const r = round;
  if (!r) return;
  const p = r.players.find((x) => x.golferId === golferId);
  if (!p) return;
  p.holes[hole - 1] = strokes;
  emit();
}

/**
 * Overlay the latest backend strokes onto the active round's players,
 * skipping only cells this device edited and hasn't confirmed saved yet
 * (see `markLocalScoreEdit`) or that are still waiting in the offline queue
 * — those local values are newer than anything the server broadcast, and
 * applying the stale remote value would silently revert what the user just
 * tapped. Every other cell follows the server, including untouched players
 * on the hole currently being scored (a watch or teammate entry). Returns
 * null when the payload doesn't belong to the active round (stale queued
 * broadcasts must never corrupt the current display).
 */
export function mergeBackendRoundIntoActive(backend: Record<string, unknown>): LiveRound | null {
  const current = round;
  if (!current || backend.id !== current.id) return null;
  const participants = (backend.participants as Array<Record<string, unknown>> | undefined) ?? [];
  const players = current.players.map((p) => {
    const bp = participants.find((x) => x.account_id === p.golferId);
    const scores = (bp?.scores as Array<Record<string, unknown>> | undefined) ?? [];
    const holes = [...p.holes];
    for (const s of scores) {
      const hole = Number(s.hole_number);
      const strokes = Number(s.strokes);
      if (localEdits.has(editKey(p.golferId, hole))) continue;
      if (hasPendingScoreSave({ roundId: current.id, accountId: p.golferId, holeNumber: hole })) continue;
      if (Number.isInteger(hole) && hole >= 1 && hole <= holes.length && Number.isInteger(strokes)) {
        holes[hole - 1] = strokes;
      }
    }
    return { ...p, holes };
  });
  // Flight members who joined after this phone started the round.
  for (const bp of participants) {
    const id = bp.account_id as string | undefined;
    if (!id || players.some((p) => p.golferId === id) || !["active", "completed"].includes(String(bp.status))) continue;
    const holes = new Array<number | null>(current.holes.length || 18).fill(null);
    for (const s of (bp.scores as Array<Record<string, unknown>> | undefined) ?? []) {
      const hole = Number(s.hole_number);
      if (Number.isInteger(hole) && hole >= 1 && hole <= holes.length) holes[hole - 1] = Number(s.strokes);
    }
    const handicap = typeof bp.handicap === "number" ? bp.handicap : undefined;
    players.push({
      golferId: id,
      name: (bp.name as string | undefined) ?? "Player",
      grade: gradeFor(handicap),
      avatar: bp.avatar_url as string | undefined,
      index: handicap ?? 28,
      holes,
    });
  }
  return { ...current, players };
}

/** Marks a player withdrawn in the local view model — call only after the
 *  backend call succeeds, so local state never claims a removal that
 *  didn't actually take effect server-side. */
export function markPlayerWithdrawn(golferId: string) {
  const r = round;
  if (!r) return;
  const p = r.players.find((x) => x.golferId === golferId);
  if (!p) return;
  p.withdrawn = true;
  emit();
}

function applyHoleMeta(r: LiveRound) {
  const meta = r.holes[r.hole - 1];
  r.par = meta?.par ?? null;
  r.yards = meta?.yards ?? null;
}

export function nextHole() {
  const r = round;
  if (!r) return;
  r.hole = Math.min(r.holes.length || 18, r.hole + 1);
  applyHoleMeta(r);
  emit();
}

export function prevHole() {
  const r = round;
  if (!r) return;
  r.hole = Math.max(1, r.hole - 1);
  applyHoleMeta(r);
  emit();
}

/** Jump to a specific hole (e.g. a hole the watch entered). */
export function goToHole(hole: number) {
  const r = round;
  if (!r) return;
  r.hole = Math.max(1, Math.min(r.holes.length || 18, hole));
  applyHoleMeta(r);
  emit();
}

/** Holes completed (non-null). */
export function thruOf(p: RoundScoreRow): number {
  return p.holes.filter((h) => h != null).length;
}

/** Cumulative strokes for a player. */
export function strokesOf(p: RoundScoreRow): number {
  return p.holes.reduce<number>((sum, h) => (h == null ? sum : sum + h), 0);
}

/** Whether a round's tee time has arrived. A round with no `teeDate`/`teeTime`
 *  (e.g. started immediately from play-setup, not booked for a future slot)
 *  is always startable. */
export function isRoundStartable(r: Pick<LiveRound, "teeDate" | "teeTime">, now: Date = new Date()): boolean {
  if (!r.teeDate) return true;
  // Tee date/time are club-local (Lagos) wall-clock values.
  return hasClubTimeArrived(r.teeDate, r.teeTime, now);
}

/** Cumulative to-par for a player across the holes they've played. */
export function toParOf(p: RoundScoreRow, holes: RoundHoleMeta[]): number {
  let par = 0;
  p.holes.forEach((h, i) => {
    if (h != null) par += holes[i]?.par ?? 0;
  });
  return strokesOf(p) - par;
}
