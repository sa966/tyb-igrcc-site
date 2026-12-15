import { useEffect, useState } from "react";
import { AppState, Platform } from "react-native";
import { router } from "expo-router";
import { EventEmitter, requireNativeModule } from "expo-modules-core";
import { appConfig } from "@tyb/config";
import { client } from "./client";
import { createScoreSocket } from "./ws";
import { getActiveRound, setActiveRound, updateHoleScore, goToHole, mergeBackendRoundIntoActive } from "../features/round/store";
import type { LiveRound, RoundHoleMeta, RoundScoreRow } from "../features/round/store";
import type { RoundWithScores } from "@tyb/schema";
import { gradeFor } from "./grade-for";
import { serverErrorMessage } from "./errors";
import { fetchPlayableBookings } from "../features/booking/playable";
import { clubTodayISO, isClubTimeInFuture, isClubToday, secondsUntilClubTime } from "./club-time";
import { dateLabel } from "../features/player/home-data";
import { isPermanentScoreRejection } from "../features/round/score-sync";

/**
 * Phone-relay bridge for the TYB watch companion apps.
 *
 * The watch never talks to the backend directly. It connects to the paired
 * phone (WatchConnectivity on iOS, Wearable Data Layer on Android) and this
 * module does the real network/auth work through the same API client and
 * WebSocket channel the phone screens already use.
 *
 * The native module is injected by the `withTybWatch` config plugin and lives
 * under `apps/mobile/modules/phone` (inline Expo module). On web/simulator it
 * is a no-op — the phone app simply keeps working without a watch.
 */

export interface WatchScorePayload {
  localId?: string;
  roundId: string;
  accountId: string;
  holeNumber: number;
  strokes: number;
  sentAt?: string;
}

export interface WatchLocationPayload {
  roundId: string;
  playerId: string;
  lat: number;
  lng: number;
  accuracy?: number;
}

export interface WatchHoleMeta {
  index: number;
  par: number | null;
  yards: number | null;
  lat?: number;
  lng?: number;
  radiusMeters?: number;
}

export interface WatchRoundConfig {
  roundId: string;
  name: string;
  format: string;
  hole: number;
  holes: WatchHoleMeta[];
  players: Array<{ golferId: string; name: string; index: number; grade: string }>;
  startedAt: string;
  locationOptIn: boolean;
}

export type WatchSyncStatus = "synced" | "queued" | "offline";

let native: Record<string, unknown> | null = null;
try {
  if (Platform.OS !== "web") {
    const mod = requireNativeModule("TybWatchRelay");
    native = mod;
    console.log("TYB_WATCH_RELAY requireNativeModule ok, methods=" + JSON.stringify(Object.keys(mod)));
  }
} catch (e) {
  console.warn("TYB_WATCH_RELAY requireNativeModule failed: " + (e as Error)?.message);
  native = null;
}

let emitter: InstanceType<typeof EventEmitter> | null = null;
if (native) {
  try {
    emitter = new EventEmitter(native as any);
  } catch {
    emitter = null;
  }
}

let socket: ReturnType<typeof createScoreSocket> | null = null;
let activeRoundId: string | null = null;

/** Whether watch requests may be served: only for a signed-in session that
 *  has cleared the biometric lock (see useWatchRelay). While false, inbound
 *  requests are refused — the watch keeps scores queued until it gets an ack. */
let relayEnabled = false;

/** Serialize a phone-side live round into the wire contract the watch expects. */
export function roundToWatchConfig(round: LiveRound, locationOptIn = false): WatchRoundConfig {
  return {
    roundId: round.id,
    name: round.name,
    format: round.format,
    hole: round.hole,
    holes: round.holes.map((h, i) => ({ index: i + 1, par: h.par, yards: h.yards })),
    players: round.players.map((p) => ({
      golferId: p.golferId,
      name: p.name,
      index: p.index,
      grade: p.grade,
    })),
    startedAt: round.startedAt,
    locationOptIn,
  };
}

/** True when a native watch relay is available on this device. */
export function isWatchBridgeAvailable(): boolean {
  return native != null;
}

function callNative(name: string, ...args: unknown[]) {
  if (!native || typeof (native as any)[name] !== "function") return;
  try {
    (native as any)[name](...args);
  } catch {
    // bridge failures must never break the phone app
  }
}

// ---------------------------------------------------------------------------
// Outbound (phone -> watch)
// ---------------------------------------------------------------------------

export function watchSendRoundConfig(config: WatchRoundConfig) {
  callNative("sendRoundConfig", config);
}

/**
 * Score ack to the watch. Neither watch app has a "rejected" status: the
 * iOS watch drops its queued score on any ack carrying its localId, the
 * Wear OS watch only flips its sync badge on `ok`. So a score the server
 * permanently refused (4xx) is acked `ok: true` — telling both watches to
 * stop retrying it — with `rejected: true` plus an `error` message as extra
 * fields (ignored by current watch builds, available to future ones).
 */
export function watchSendScoreAck(payload: {
  roundId: string;
  holeNumber: number;
  accountId?: string;
  localId?: string;
  ok: boolean;
  rejected?: boolean;
  error?: string;
}) {
  callNative("sendScoreAck", payload);
}

/** Push a persisted score to the watch so it stays in realtime lockstep. */
export function watchSendScore(payload: { roundId: string; accountId: string; holeNumber: number; strokes: number }) {
  callNative("sendScore", payload);
}

export function watchSendSyncStatus(status: WatchSyncStatus, pending = 0) {
  callNative("sendSyncStatus", { status, pending });
}

export function watchSendHole(roundId: string, holeNumber: number) {
  callNative("sendHole", { roundId, holeNumber });
}

export function watchSendSummary(payload: Record<string, unknown>) {
  callNative("sendSummary", payload);
}

/** Send the watch a history list it requested (from `/history_request`).
 *  `trend` is the signed-in golfer's strokes-to-par for the first few holes
 *  played (e.g. `[-1, 0, 1]` = birdie, par, bogey), used to draw the watch's
 *  score-trend dots — omitted when it can't be resolved. */
export function watchSendHistory(
  rounds: Array<{ roundId: string; name: string; date: string; status: string; players: string[]; trend?: number[] }>
) {
  callNative("sendHistory", { rounds });
}

/** Send the watch a single starter-check QR payload (legacy, kept for compat). */
export function watchSendQr(payload: { title: string; url: string }) {
  callNative("sendQr", payload);
}

/** Send the watch all active booking QR passes as a list. */
export function watchSendQrPasses(passes: Array<{ title: string; url: string; teeDate: string; teeTime: string }>) {
  callNative("sendQrPasses", { passes });
}

/** Answers the watch's "New round" screen with suggested playing partners
 *  (from `/create_round_options_request`) — the same `listMembers()` source
 *  the phone's play-setup screen suggests from. Not GPS-proximity "who's on
 *  the course right now": no backend capability for that exists today, this
 *  is recent/suggested club members, same as the phone. */
export function watchSendCreateRoundOptions(payload: {
  players: Array<{ golferId: string; name: string; index: number; grade: string }>;
}) {
  callNative("sendCreateRoundOptions", payload);
}

/** Tells the watch a `/create_round_request` failed, so it can fall back to
 *  showing an error instead of hanging on "creating round…". */
export function watchSendCreateRoundError(message: string) {
  callNative("sendCreateRoundError", { message });
}

/** Push the next tee time so the watch can run a live countdown. */
export function watchSendTeeCountdown(payload: { bookingId: string; title: string; teeDate: string; teeTime: string; startsInSeconds: number }) {
  callNative("sendTeeCountdown", payload);
}

/**
 * Convenience wrapper used the moment a booking is confirmed: turns a tee slot
 * into a watch countdown that counts down to the tee-off time.
 */
export function watchPushTeeCountdown(opts: {
  bookingId: string;
  title: string;
  teeDate: string; // YYYY-MM-DD
  teeTime: string; // HH:MM:SS or HH:MM
}) {
  const { bookingId, title, teeDate, teeTime } = opts;
  const hm = (teeTime || "12:00").slice(0, 5);
  // Tee date/time are club-local (Lagos) wall-clock values.
  const startsInSeconds = secondsUntilClubTime(teeDate, hm) ?? 0;
  watchSendTeeCountdown({ bookingId, title, teeDate, teeTime: hm, startsInSeconds });
}

export function watchSendLocationConfig(enabled: boolean, intervalSeconds: number) {
  callNative("sendLocationConfig", { enabled, intervalSeconds });
}

export async function watchActivate() {
  callNative("activate");
}

// ---------------------------------------------------------------------------
// Inbound (watch -> phone): relay into the existing contracts
// ---------------------------------------------------------------------------

async function handleScore(payload: WatchScorePayload) {
  const { roundId, accountId, holeNumber, strokes } = payload;
  const ack = {
    roundId,
    holeNumber,
    accountId,
    localId: payload.localId,
    ok: false,
  };
  if (!roundId || !accountId || !holeNumber) {
    watchSendScoreAck(ack);
    return;
  }
  // Guard: only reflect the score in the phone UI when it belongs to the
  // round we're actively scoring — stale queued scores must never corrupt
  // the current round's display (they still persist to their own round).
  if (getActiveRound()?.id === roundId) {
    updateHoleScore(accountId, holeNumber, strokes);
  }
  try {
    await client().recordScores(roundId, [
      { account_id: accountId, hole_number: holeNumber, strokes },
    ]);
    watchSendScoreAck({ ...ack, ok: true });
    watchSendSyncStatus("synced", 0);
  } catch (e) {
    if (isPermanentScoreRejection(e)) {
      // The server refused this score for good (round locked, booking
      // cancelled, not allowed to score this player…) — retrying can never
      // succeed, so tell the watch to drop it. See watchSendScoreAck.
      watchSendScoreAck({
        ...ack,
        ok: true,
        rejected: true,
        error: serverErrorMessage(e) ?? "Score rejected by the server",
      });
      watchSendSyncStatus("synced", 0);
      return;
    }
    // Offline-first: the watch keeps the score queued and retries on reconnect.
    watchSendScoreAck(ack);
    watchSendSyncStatus("offline", 1);
  }
}

async function handleLocation(payload: WatchLocationPayload) {
  const { roundId, playerId, lat, lng, accuracy } = payload;
  if (!socket || !socket.isOpen) return;
  socket.emit("location:update", {
    roundId,
    playerId,
    lat,
    lng,
    accuracy: accuracy ?? 0,
  });
}

async function handleJoinRound() {
  watchSyncActiveRound();
}

/** Watch tapped "Start round" — drop the player into the phone's play setup. */
async function handleStartRound() {
  router.replace("/player/play-setup");
}

/** Watch tapped a history round — open it as the live round on the phone. */
async function handleOpenRound(payload: { roundId?: string }) {
  const roundId = payload?.roundId;
  if (!roundId) return;
  try {
    const restored = await buildLiveRoundFromBackend(roundId);
    if (!restored) return;
    setActiveRound(restored);
    activeRoundId = restored.id;
    watchSendRoundConfig(roundToWatchConfig(restored));
    watchSendSyncStatus("synced", 0);
    ensureSocket(restored.id);
    router.replace("/player/live-scoring");
  } catch {
    // ignore — the phone UI is untouched on failure
  }
}

/** Watch opened its "New round" screen — send back up to 4 suggested playing
 *  partners (same source the phone's play-setup screen suggests from). */
async function handleCreateRoundOptionsRequest() {
  try {
    const suggestions = await client().listMembers(1, 4);
    watchSendCreateRoundOptions({
      players: suggestions.map((a) => ({
        golferId: a.id,
        name: [a.first_name, a.last_name].filter(Boolean).join(" ") || a.username || "Member",
        index: a.handicap ?? 12,
        grade: gradeFor(a.handicap),
      })),
    });
  } catch {
    watchSendCreateRoundOptions({ players: [] });
  }
}

/** Full round-creation payload the watch's "New round" screen submits. */
export interface WatchCreateRoundPayload {
  grouping: "individual" | "pair" | "team";
  scoringFormat: "stroke" | "stableford" | "match";
  holeType: "full_18" | "front_9" | "back_9";
  startingHole: number;
  teeColor: string;
  /** Other golfers' account ids — the signed-in golfer is always added too,
   *  so an empty array means "playing alone." */
  playerIds: string[];
}

const GROUPING_LABEL: Record<WatchCreateRoundPayload["grouping"], string> = {
  individual: "Individual",
  pair: "Pairs",
  team: "Team",
};

const SCORING_LABEL: Record<WatchCreateRoundPayload["scoringFormat"], string> = {
  stroke: "Stroke play",
  stableford: "Stableford",
  match: "Match play",
};

/** Watch submitted its on-watch "New round" flow — creates the round on the
 *  backend exactly like play-setup.tsx does (same round_settings shape,
 *  `source: "watch"` tags it for the "started from watch" badge elsewhere in
 *  the app), then hands the live round straight back to the watch so it can
 *  jump into scoring without ever opening the phone screen. */
async function handleCreateRoundRequest(payload: WatchCreateRoundPayload) {
  try {
    const me = await client().me();
    const participantIds = Array.from(new Set([me.id, ...payload.playerIds]));
    const groupLabel = `${GROUPING_LABEL[payload.grouping]} · ${SCORING_LABEL[payload.scoringFormat]}`;

    // Rounds are played on a confirmed tee-time booking; the watch has no
    // picker, so it uses the golfer's earliest confirmed booking teeing off
    // *today* (club-local). A future day's booking must never be used to
    // start a round now.
    const [booking] = (await fetchPlayableBookings())
      .filter((b) => isClubToday(b.tee_date))
      .sort((a, b) => (a.tee_time ?? "").localeCompare(b.tee_time ?? ""));
    if (!booking) {
      watchSendCreateRoundError("No tee time booked for today");
      return;
    }

    const created = await client().createRound({
      name: `${groupLabel} · ${dateLabel(booking.tee_date ?? clubTodayISO())}`,
      hole_type: payload.holeType,
      starting_hole: payload.startingHole,
      tee_time_booking_id: booking.id,
      participants: participantIds.map((id) => ({ account_id: id })),
    });

    // createRound()'s round_settings only keeps a fixed allowlist of keys —
    // tee_boxes/source aren't in it and get silently dropped. A follow-up
    // update() genuinely merges arbitrary keys, so that's how these persist.
    await client()
      .updateRound(created.id, {
        tee_boxes: Object.fromEntries(participantIds.map((id) => [id, payload.teeColor])),
        source: "watch",
      })
      .catch(() => {});

    const restored = await buildLiveRoundFromBackend(created.id);
    if (!restored) throw new Error("round created but could not be loaded");
    setActiveRound(restored);
    activeRoundId = restored.id;
    watchSendRoundConfig(roundToWatchConfig(restored));
    watchSendSyncStatus("synced", 0);
    ensureSocket(restored.id);
    router.replace("/player/live-scoring");
  } catch (e) {
    watchSendCreateRoundError(serverErrorMessage(e) ?? (e instanceof Error ? e.message : "Couldn't create the round"));
  }
}

/** Number of leading holes-played sent per round for the watch's trend dots —
 *  enough to read a round's shape without overflowing a 40mm history row. */
const MAX_TREND_HOLES = 9;

/** Signed-in golfer's strokes-to-par for the holes they've played in
 *  `roundId`, oldest hole first, capped to `MAX_TREND_HOLES`. Best-effort:
 *  any failure (no scorecard yet, golfer didn't play) just omits the trend,
 *  the watch already renders history rows fine without it. */
async function fetchTrend(roundId: string, accountId: string): Promise<number[] | undefined> {
  try {
    const card = await client().getRoundScorecard(roundId);
    const parByHole = new Map((card?.holes ?? []).map((h): [number, number] => [h.hole_number, h.par]));
    const mine = (card?.participants ?? []).find((p) => p.account_id === accountId);
    if (!mine) return undefined;
    const diffs = mine.scores
      .slice()
      .sort((a, b) => a.hole_number - b.hole_number)
      .map((s) => ({ strokes: s.strokes, par: s.par ?? parByHole.get(s.hole_number) }))
      .filter((s): s is { strokes: number; par: number } => s.par != null)
      .map((s) => s.strokes - s.par);
    return diffs.length ? diffs.slice(0, MAX_TREND_HOLES) : undefined;
  } catch {
    return undefined;
  }
}

/** Watch opened its History screen — respond with the player's past rounds. */
async function handleHistoryRequest() {
  try {
    const [res, me] = await Promise.all([client().getRoundsAll(), client().me().catch(() => null)]);
    const list = (Array.isArray(res) ? res : []).slice(0, 12);
    const rounds = await Promise.all(
      list.map(async (r) => ({
        roundId: r.id,
        name: r.name ?? "Round",
        date: r.start_date ?? r.created_at ?? "",
        status: r.is_complete ? "complete" : "active",
        players: (r.participants ?? []).map((p) => p.name ?? "").filter(Boolean),
        trend: me?.id ? await fetchTrend(r.id, me.id) : undefined,
      }))
    );
    watchSendHistory(rounds);
  } catch {
    watchSendHistory([]);
  }
}

/** Watch opened its Starter Pass — respond with a scannable booking QR.
 *  Encoded as a `tyb://` deep link (the app's own registered scheme, see
 *  app.json's `scheme`) rather than an `https://` URL: Expo Router maps it
 *  straight to `/starter/check-in?booking=<ref>` with zero extra
 *  infrastructure, since custom schemes need no domain verification the way
 *  universal links (AASA/assetlinks hosting) do. The starter workspace's
 *  own camera scanner (`/starter/scan`) also parses this format directly. */
async function handleQrRequest() {
  try {
    const all = await client().getMyBookings(undefined, "all");
    const now = new Date();
    const upcoming = (all ?? [])
      .filter((b) => {
        if (b.booking_status === "cancelled") return false;
        if (!b.tee_date || !b.tee_time) return false;
        // Tee date/time are club-local (Lagos) wall-clock values.
        return isClubTimeInFuture(b.tee_date, (b.tee_time || "").slice(0, 5), now);
      })
      .sort((a, b) => `${a.tee_date} ${a.tee_time}`.localeCompare(`${b.tee_date} ${b.tee_time}`));

    if (upcoming.length === 0) {
      watchSendQrPasses([]);
      return;
    }

    const passes = upcoming.map((b) => ({
      title: b.name ?? `Tee ${b.tee_time?.slice(0, 5) ?? ""}`,
      // The watch's QR encoder is a fixed-capacity implementation (up to
      // version 6, ~106 bytes) that silently renders nothing past that —
      // the full `tyb://starter/check-in?booking=` deep-link routinely blew
      // past it. The bare reference is dramatically shorter and the
      // starter's scanner (starter/scan.tsx) already accepts it directly.
      url: b.booking_reference,
      teeDate: b.tee_date ?? "",
      teeTime: (b.tee_time ?? "").slice(0, 5),
    }));
    watchSendQrPasses(passes);
  } catch {
    watchSendQrPasses([]);
  }
}

/** Rebuild a `LiveRound` from the backend so a round can be resumed on the
 *  phone from the watch, or from the player home screen's "Resume round"
 *  entry point after the app process was killed mid-round. */
export async function buildLiveRoundFromBackend(roundId: string): Promise<LiveRound | null> {
  const [board, scorecard] = await Promise.all([
    client().getRoundWithScores(roundId).catch(() => null),
    client().getRoundScorecard(roundId).catch(() => null),
  ]);
  if (!board) return null;

  const holes: RoundHoleMeta[] = (scorecard?.holes ?? []).map((h) => ({
    par: h.par ?? null,
    yards: h.metres_gents != null ? Math.round(h.metres_gents * 1.0936133) : null,
  }));
  const holeCount = board.hole_count || holes.length || 18;
  while (holes.length < holeCount) holes.push({ par: null, yards: null });
  holes.length = holeCount;

  const players: RoundScoreRow[] = (board.participants ?? []).map((p) => {
    const perHole = new Array<number | null>(holeCount).fill(null);
    for (const s of p.scores ?? []) {
      if (s.hole_number >= 1 && s.hole_number <= holeCount) perHole[s.hole_number - 1] = s.strokes;
    }
    return {
      golferId: p.account_id,
      name: p.name ?? "Player",
      grade: gradeFor(p.handicap),
      avatar: p.avatar_url,
      index: p.handicap ?? 28,
      holes: perHole,
      withdrawn: p.status === "withdrawn",
    };
  });

  const thru = players.reduce((max, p) => Math.max(max, p.holes.filter((h) => h != null).length), 0);
  const settings = (board.round_settings ?? board.settings ?? {}) as Record<string, unknown>;
  return {
    id: board.id,
    name: board.name ?? "Round",
    format: board.type ?? "Stroke play",
    hole: Math.min(holeCount, thru + 1),
    par: holes[Math.min(holeCount - 1, thru)]?.par ?? null,
    yards: holes[Math.min(holeCount - 1, thru)]?.yards ?? null,
    holes,
    startedAt: board.start_date ?? board.created_at ?? "",
    teeDate: board.start_date,
    teeTime: board.start_time,
    players,
    source: typeof board.settings?.source === "string" ? board.settings.source : undefined,
    // "self_only" rounds come back from the backend with only the requester
    // as a participant, so the scoring screen's default (anyone) behavior is
    // already correct for them — only "scattered" needs UI restrictions.
    scoreEntryMode: settings.score_entry_mode === "scattered" ? "scattered" : "anyone",
    scoringFormat:
      (board.scoring_format ?? settings.scoring_format) === "stableford" ? "stableford" : "stroke",
  };
}

/** Load a round into the active-round store and open live-scoring on it.
 *  Entry points that tap into an in-progress round (recent-rounds list, home
 *  screen) must go through this rather than a bare `router.push` — the
 *  scoring screen only knows about whatever round is already in the store,
 *  so without this it would show a stale/wrong/missing round, and its
 *  tee-off gate has nothing to check against. */
export async function openRoundInLiveScoring(roundId: string): Promise<void> {
  const live = await buildLiveRoundFromBackend(roundId);
  if (live) setActiveRound(live);
  router.push("/player/live-scoring");
}

/**
 * Push the current active round (if any) to the paired watch and open its
 * live socket channel. Safe to call any time (round start, app foreground,
 * watch join) — no-ops when there is no active round or no native bridge.
 */
export function watchSyncActiveRound() {
  const round = getActiveRound();
  if (!round) {
    watchSendSyncStatus("offline", 0);
    return;
  }
  activeRoundId = round.id;
  watchSendRoundConfig(roundToWatchConfig(round));
  watchSendSyncStatus("synced", 0);
  ensureSocket(round.id);
}

/** Push a hole change to the paired watch so it follows the phone. */
export function watchSyncHole() {
  const round = getActiveRound();
  if (!round) return;
  watchSendHole(round.id, round.hole);
}

/**
 * Push every score that changed between two round states to the watch.
 */
function pushScoreUpdates(prev: LiveRound | null, next: LiveRound) {
  if (!prev) return;
  for (const np of next.players) {
    const op = prev.players.find((p) => p.golferId === np.golferId);
    np.holes.forEach((strokes, i) => {
      if (strokes != null && strokes !== op?.holes[i]) {
        watchSendScore({ roundId: next.id, accountId: np.golferId, holeNumber: i + 1, strokes });
      }
    });
  }
}

function ensureSocket(roundId: string) {
  if (socket && socket.isOpen && activeRoundId === roundId) return;
  socket?.close();
  activeRoundId = roundId;
  void (async () => {
    // The socket reads a fresh access token on every (re)connect and
    // refreshes it when the server rejects it (close code 1008).
    socket = createScoreSocket({
      url: appConfig.wsUrl,
      onEvent: (event) => {
        if (event.type === "round_scores_update") {
          const merged = mergeBackendRoundIntoActive((event.round as Record<string, unknown>) ?? {});
          if (merged) {
            const prev = getActiveRound();
            setActiveRound(merged);
            pushScoreUpdates(prev, merged);
          }
        }
      },
    });
    socket.open();
    socket.subscribe(`round:${roundId}:scores`);
  })();
}

export function watchSyncRound(roundId: string) {
  ensureSocket(roundId);
}

export function watchStop() {
  socket?.close();
  socket = null;
  activeRoundId = null;
  callNative("stop");
}

/** Sign-out / session expiry: tell the watch there's no session (no round,
 *  no tee passes) and stop relaying. `useWatchRelay` re-activates the
 *  bridge on the next sign-in. */
export function watchSignOut() {
  relayEnabled = false;
  watchSendSyncStatus("offline", 0);
  watchSendQrPasses([]);
  watchStop();
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

/**
 * Subscribe to events coming from the paired watch. Mount once at app boot.
 * `enabled` must only be true for a signed-in session that has cleared the
 * biometric lock: while false, the watch's requests (scores, history, QR
 * passes, new round, open round…) are refused rather than served from a
 * locked or signed-out phone.
 */
export function useWatchRelay(enabled: boolean): { available: boolean; syncStatus: WatchSyncStatus | null } {
  const [syncStatus, setSyncStatus] = useState<WatchSyncStatus | null>(null);

  useEffect(() => {
    if (!emitter) return;
    const gated =
      <P,>(handler: (p: P) => void, refuse?: (p: P) => void) =>
      (p: P) => {
        if (relayEnabled) handler(p);
        else refuse?.(p);
      };
    const subs = [
      // Refused scores get no ack, so the watch keeps them queued and
      // resends once the phone is unlocked / signed in.
      emitter.addListener("onScore", gated((p: WatchScorePayload) => void handleScore(p))),
      emitter.addListener("onLocationUpdate", gated((p: WatchLocationPayload) => void handleLocation(p))),
      emitter.addListener(
        "onHoleEntered",
        gated((p: { roundId: string; holeNumber: number }) => {
          if (p?.roundId === activeRoundId) {
            goToHole(p.holeNumber);
          }
        }),
      ),
      emitter.addListener("onJoinRound", gated(() => void handleJoinRound())),
      emitter.addListener("onStartRound", gated(() => void handleStartRound())),
      emitter.addListener(
        "onCreateRoundOptionsRequest",
        gated(
          () => void handleCreateRoundOptionsRequest(),
          () => watchSendCreateRoundOptions({ players: [] }),
        ),
      ),
      emitter.addListener(
        "onCreateRoundRequest",
        gated(
          (p: WatchCreateRoundPayload) => void handleCreateRoundRequest(p),
          () => watchSendCreateRoundError("Open TYB Golf on your phone and sign in first"),
        ),
      ),
      emitter.addListener("onOpenRound", gated((p: { roundId?: string }) => void handleOpenRound(p))),
      emitter.addListener("onHistoryRequest", gated(() => void handleHistoryRequest(), () => watchSendHistory([]))),
      emitter.addListener("onQrRequest", gated(() => void handleQrRequest(), () => watchSendQrPasses([]))),
      emitter.addListener("onSyncStatus", (p: { status: WatchSyncStatus; pending?: number }) => {
        console.log("TYB_WATCH_RELAY onSyncStatus=" + JSON.stringify(p));
        setSyncStatus(p?.status ?? null);
      }),
      emitter.addListener(
        "onRoundSummary",
        gated((p: { roundId: string }) => {
          watchSendSummary(p);
        }),
      ),
    ];
    console.log("TYB_WATCH_RELAY useWatchRelay mounted, native=" + !!native + " emitter=" + !!emitter);
    const appSub = AppState.addEventListener("change", (state) => {
      if (state === "active" && relayEnabled) watchSyncActiveRound();
    });
    return () => {
      for (const sub of subs) sub.remove();
      appSub.remove();
    };
  }, []);

  useEffect(() => {
    relayEnabled = enabled;
    if (!enabled) return;
    void watchActivate();
    void watchSyncActiveRound();
  }, [enabled]);

  return { available: native != null, syncStatus };
}
