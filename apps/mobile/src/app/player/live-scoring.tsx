import React, { useEffect, useRef, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ChevronLeft, ChevronRight, MoreVertical } from "lucide-react-native";
import { BottomAction, Button, dialog, IconButton, Pressable, Screen, Text, toParLabel } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { useConnectivity } from "../../lib/use-connectivity";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import {
  useActiveRound,
  goToHole,
  toParOf,
  updateHoleScore,
  clearActiveRound,
  queuePendingScoreSave,
  clearPendingScoreSave,
  isRoundStartable,
  markLocalScoreEdit,
  clearLocalScoreEdit,
  hasUnsavedLocalScores,
  getActiveRound,
  subscribe as subscribeRound,
} from "../../features/round/store";
import { completeRoundOrQueue, isPermanentScoreRejection } from "../../features/round/score-sync";
import { formatClubClock, parseClubDateTime } from "../../lib/club-time";
import type { LiveRound, RoundScoreRow } from "../../features/round/store";
import { useRoundRealtime } from "../../features/round/realtime";
import { isStableford, stablefordPoints, useStablefordContext } from "../../features/round/stableford";
import { watchSyncHole, watchSendScore } from "../../lib/watch-relay";
import { RoundCompleteModal } from "../../components/round-complete-modal";
import { checkForNewAchievements } from "../../features/achievements/celebrations";
import { EventBoard } from "../../features/leaderboard/EventBoard";
import { RoleScreen } from "../../components/role-screen";
import { HoleScoringPanel, type PanelPlayer } from "../../features/round/HoleScoringPanel";

/** Account types that oversee every round and may score tournament rounds. */
const STAFF_SCORERS = new Set(["admin", "staff", "marshal"]);

/** Outcome of syncing a hole's scores: saved, queued offline for retry, or
 *  refused by the server (4xx — retrying won't help). */
type PersistStatus = { status: "saved" } | { status: "queued" } | { status: "rejected"; message: string };

type TournamentGate =
  | { roundId: string; tournamentId: null; canScore: true }
  | { roundId: string; tournamentId: string; canScore: boolean };

/**
 * Tournament rounds are scored by marshals / approved scorers only (the
 * backend rejects anyone else). Resolve whether this round belongs to a
 * tournament and, if so, whether the signed-in user holds a scoring scope,
 * so non-scorers get the live leaderboard instead of a score pad whose
 * every save would be refused. `null` while still checking.
 */
function useTournamentScoringGate(roundId: string | undefined, accountType: string | undefined): TournamentGate | null {
  const [gate, setGate] = useState<TournamentGate | null>(null);
  useEffect(() => {
    if (!roundId) return;
    let cancelled = false;
    void (async () => {
      let tournamentId: string | null = null;
      try {
        const board = await client().getRoundWithScores(roundId);
        tournamentId = board.tournament_id ?? null;
      } catch {
        // Offline / transient: fall back to the casual behaviour; the
        // backend still enforces tournament scoring rights on save.
        tournamentId = null;
      }
      if (cancelled) return;
      if (!tournamentId) {
        setGate({ roundId, tournamentId: null, canScore: true });
        return;
      }
      if (STAFF_SCORERS.has(String(accountType ?? "").toLowerCase())) {
        setGate({ roundId, tournamentId, canScore: true });
        return;
      }
      let canScore = false;
      try {
        const perms = await client().getMyScoringPermissions(tournamentId);
        canScore = (perms?.scopes ?? []).length > 0;
      } catch {
        canScore = false;
      }
      if (!cancelled) setGate({ roundId, tournamentId, canScore });
    })();
    return () => {
      cancelled = true;
    };
  }, [roundId, accountType]);
  return gate && gate.roundId === roundId ? gate : null;
}

/** Every *active* player has a score for every hole — used only as a passive
 *  safety net for rounds completed via scores streaming in from elsewhere
 *  (watch, another device), not as a gate on the player's own "Complete
 *  round" tap: that's an explicit action and must complete the round on its
 *  own, whether or not every hole ended up with a saved score. A withdrawn
 *  player's remaining (never-to-be-entered) holes don't block this. */
function isRoundComplete(r: LiveRound): boolean {
  const active = r.players.filter((p) => !p.withdrawn);
  return r.holes.length > 0 && active.length > 0 && active.every((p) => p.holes.every((h) => h != null));
}

/** One-shot guard so the celebration fires only once per round. */
let celebratedRoundId: string | null = null;

export default function LiveScoringScreen() {
  const { profile, workspace } = useAuth();
  const connectivity = useConnectivity();
  const round = useActiveRound();
  const [celebrationOpen, setCelebrationOpen] = useState(false);
  const scoringGate = useTournamentScoringGate(round?.id, profile?.account_type);

  // Live score sync: subscribe to the active round's scores channel so
  // scores entered on other devices (teammates, marshal, watch) merge into
  // the store and this screen updates in realtime.
  useRoundRealtime();

  useEffect(() => {
    if (!round || celebratedRoundId === round.id || !isRoundComplete(round)) return;
    // Completing locks the round server-side; never do it while this
    // device still has score saves in flight or queued for it.
    if (hasUnsavedLocalScores(round.id)) return;
    celebratedRoundId = round.id;
    void (async () => {
      // Offline → queued; the score sync service completes it once the
      // round's queued scores have flushed. The celebration still shows,
      // scores are already persisted (or queued).
      await completeRoundOrQueue(round.id, { queueOnFailure: true });
      setCelebrationOpen(true);
    })();
  }, [round]);

  const completeNow = () => {
    if (round) celebratedRoundId = round.id;
    setCelebrationOpen(true);
  };

  if (!round) {
    return (
      <Screen>
        <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg, flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Back"
            onPress={() => {
              if (router.canGoBack()) router.back();
              else router.replace("/player");
            }}
            style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}
          >
            <ChevronLeft size={16} strokeWidth={2.8} color={semantic.colors.text} />
          </Pressable>
          <Text variant="label" style={{ color: semantic.colors.text }}>Live scoring</Text>
          <View style={{ width: 36 }} />
        </View>
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: spacing.xl, gap: spacing.lgx }}>
          <Text variant="body" tone="textMuted">No active round yet.</Text>
          <Button label="Start a round" onPress={() => router.replace("/player/play-setup")} />
        </View>
      </Screen>
    );
  }

  // A round booked for a future tee time (e.g. one just joined via invite)
  // shouldn't be recordable before it actually tees off — the scoring UI
  // below assumes the round is under way.
  if (!isRoundStartable(round)) {
    const teeAt = parseClubDateTime(round.teeDate, round.teeTime);
    // Club (Lagos) wall-clock time, not the device's timezone.
    const teeClock = formatClubClock(teeAt);
    const teeDay = /^(\d{4})-(\d{2})-(\d{2})/.exec(round.teeDate ?? "");
    const teeWeekday = teeDay
      ? ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][
          new Date(Date.UTC(Number(teeDay[1]), Number(teeDay[2]) - 1, Number(teeDay[3]))).getUTCDay()
        ]
      : null;
    const teeAtLabel = teeClock ? (teeWeekday ? `${teeWeekday} ${teeClock}` : teeClock) : null;
    return (
      <Screen>
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: spacing.xl, gap: spacing.lgx }}>
          <Text variant="display" style={{ fontSize: 20, color: semantic.colors.text, textAlign: "center" }}>
            {round.name} hasn't teed off yet
          </Text>
          <Text variant="body" tone="textMuted" style={{ textAlign: "center" }}>
            {teeAtLabel
              ? `Score recording opens at tee time — ${teeAtLabel}.`
              : "Score recording opens once the round tees off."}
          </Text>
          <Button
            label="Back"
            onPress={() => {
              if (router.canGoBack()) router.back();
              else router.replace("/player");
            }}
          />
        </View>
      </Screen>
    );
  }

  const goBack = () => {
    if (router.canGoBack()) router.back();
    else router.replace("/player");
  };

  // Tournament round, and this user isn't an approved scorer: no score pad,
  // just who's scoring and the live board.
  if (scoringGate?.tournamentId && !scoringGate.canScore) {
    return (
      <RoleScreen
        workspace={workspace}
        activeTab="scoreboard"
        statusBar="light"
        background="brand"
        scroll={false}
        footer={
          <View style={{ paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
            <Button tone="outline" icon={ChevronLeft} label="Back" onPress={goBack} />
          </View>
        }
      >
        <EventBoard
          tournamentId={scoringGate.tournamentId}
          fallbackName={round.name}
          headerExtra={
            <View style={{ borderRadius: radius.xl, backgroundColor: "rgba(255,255,255,0.12)", padding: spacing.lgx, gap: spacing.xs }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.textInverse }}>
                Scores are entered by the marshal
              </Text>
              <Text variant="caption" tone="textInverseMuted">
                Follow the live leaderboard here.
              </Text>
            </View>
          }
        />
      </RoleScreen>
    );
  }

  // Achievements are awarded server-side as the round completes; check once
  // the round-complete modal is out of the way so the two don't stack.
  const celebrateUnlocks = () => {
    if (profile?.id) void checkForNewAchievements(profile.id);
  };

  const finishRound = () => {
    setCelebrationOpen(false);
    clearActiveRound();
    router.replace("/player");
    celebrateUnlocks();
  };

  return (
    <>
      <LiveRoundScreen
        round={round}
        selfId={profile?.id}
        connectivity={connectivity}
        onBack={goBack}
        onComplete={completeNow}
      />
      <RoundCompleteModal
        visible={celebrationOpen}
        courseName={round.name}
        holes={round.holes.length}
        players={round.players.map((p) => p.name)}
        onViewScoreboard={() => {
          setCelebrationOpen(false);
          router.push("/player/scoreboard");
          celebrateUnlocks();
        }}
        onFinish={finishRound}
      />
    </>
  );
}

/** Overlay a local (possibly unsaved) stroke count for one hole onto a
 *  player's stored `holes` array, without mutating the original. Used so
 *  standings/par math reflect what's on the stepper right now, not just
 *  whatever was last saved to the store. */
function withLocalHole(player: RoundScoreRow, hole: number, strokes: number | undefined): RoundScoreRow {
  if (strokes == null) return player;
  const holes = [...player.holes];
  holes[hole - 1] = strokes;
  return { ...player, holes };
}

function LiveRoundScreen({
  round,
  selfId,
  onBack,
  onComplete,
}: {
  round: LiveRound;
  selfId?: string;
  connectivity: ReturnType<typeof useConnectivity>;
  onBack: () => void;
  onComplete: () => void;
}) {
  const [currentId, setCurrentId] = useState(() => {
    const active = round.players.filter((p) => !p.withdrawn);
    const me = active.find((p) => p.golferId === selfId);
    // In a "scattered" round the signed-in user records for *other* players
    // only — never themselves — so start on the first teammate, not on "me".
    if (round.scoreEntryMode !== "scattered" && me) return me.golferId;
    const firstOther = active.find((p) => p.golferId !== selfId);
    return (firstOther ?? me ?? active[0] ?? round.players[0])?.golferId;
  });
  // Stableford rounds show points per hole and a running total. The
  // stroke indexes / playing handicaps come from the backend; until they
  // load (or offline on a resumed round) only strokes are shown.
  const stablefordCtx = useStablefordContext(round.id);
  const stableford = isStableford(stablefordCtx?.format ?? round.scoringFormat) && stablefordCtx != null;
  // The hole the component is currently on, kept in a ref so background
  // save completions can tell whether a hole change happened while the
  // network call was in flight (see persistHoleScores).
  const currentHoleRef = useRef(round.hole);

  // The score(s) actually shown/edited on this hole live entirely in local
  // state — never read from the shared round store. That store is written
  // to as a side effect (for the watch relay and cross-screen persistence),
  // but a re-render of *this* component must never depend on that write
  // round-tripping back through it, since nothing here needs it to.
  const [strokes, setStrokes] = useState<Record<string, number>>({});

  // Golfer IDs whose score for the *current* hole is already confirmed
  // saved to the backend — seeded from a prior save (this session or an
  // earlier one), or added the moment a fresh save succeeds. Used to skip
  // resubmitting an unchanged value: `round.players[].holes` gets written
  // optimistically the instant a stepper changes (see setStroke), so it
  // can't tell "already saved" from "just applied locally" — and in a
  // "scattered" round, blindly resending the recorder's own already-saved
  // score (entered earlier by a teammate) alongside a genuinely new one
  // gets the *whole* batch rejected, since self-entry isn't allowed there,
  // even though nothing about that entry actually changed.
  const savedForHoleRef = useRef<Set<string>>(new Set());

  // Skips the "reset to first player" effect below on its very first run
  // (component mount) — the initial `currentId` already prefers the signed-
  // in user (see the useState initializer above), and firing the reset
  // immediately would clobber that in favor of round.players[0].
  const mountedHoleRef = useRef(false);

  // Golfer IDs the recorder has changed on the *current* hole (stepper /
  // keypad). Store updates for the current hole — a watch entry, a teammate
  // or marshal broadcast — are merged into the local strokes for everyone
  // else, but never over a value the recorder is actively entering.
  const touchedRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    currentHoleRef.current = round.hole;
    const seeded: Record<string, number> = {};
    const saved = new Set<string>();
    for (const p of round.players) {
      const v = p.holes[round.hole - 1];
      if (v != null) {
        seeded[p.golferId] = v;
        saved.add(p.golferId);
      }
    }
    setStrokes(seeded);
    touchedRef.current = new Set();
    savedForHoleRef.current = saved;
    // A fresh hole starts back on the first player the recorder may enter for
    // (in a scattered round that's the first teammate, not round.players[0]
    // which may be the recorder themself). Skipped on mount so the initial
    // "prefer the signed-in user" choice above isn't overridden.
    if (mountedHoleRef.current) {
      const firstRecordable = round.players.find((p) => !p.withdrawn && (round.scoreEntryMode !== "scattered" || p.golferId !== selfId));
      if (firstRecordable) setCurrentId(firstRecordable.golferId);
    }
    mountedHoleRef.current = true;
    // Only reseed on an actual hole change — switching the displayed player
    // (currentId) or store churn from elsewhere must not clobber in-progress
    // local edits.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round.hole]);

  // Follow store updates for the current hole (watch entries, teammates'
  // or the marshal's saves arriving over the live channel) for players the
  // recorder hasn't touched on this hole. Those values are already saved
  // server-side (or owned by the watch's own retry queue), so they're
  // marked saved and never resubmitted from here.
  useEffect(
    () =>
      subscribeRound(() => {
        const r = getActiveRound();
        if (!r || r.id !== round.id || r.hole !== currentHoleRef.current) return;
        const incoming: Record<string, number> = {};
        for (const p of r.players) {
          if (touchedRef.current.has(p.golferId)) continue;
          const v = p.holes[r.hole - 1];
          if (v != null) incoming[p.golferId] = v;
        }
        const ids = Object.keys(incoming);
        if (ids.length === 0) return;
        for (const id of ids) savedForHoleRef.current.add(id);
        setStrokes((prev) => {
          let changed = false;
          const next = { ...prev };
          for (const id of ids) {
            if (next[id] !== incoming[id]) {
              next[id] = incoming[id];
              changed = true;
            }
          }
          return changed ? next : prev;
        });
      }),
    [round.id],
  );

  const activePlayers = round.players.filter((p) => !p.withdrawn);
  // "Scattered" rounds: the signed-in user records for everyone except
  // themself — their own score is entered by a teammate (and the backend
  // rejects self-entry outright). The recordable set scopes who the scorer
  // navigates among and the "waiting on" gate, so the UI never offers (or
  // blocks on) a score the user can't legitimately enter.
  const scattered = round.scoreEntryMode === "scattered";
  const recordable = scattered ? activePlayers.filter((p) => p.golferId !== selfId) : activePlayers;
  const current = recordable.find((p) => p.golferId === currentId) ?? recordable[0] ?? activePlayers[0] ?? round.players[0];
  const currentWithLocal = withLocalHole(current, round.hole, strokes[current.golferId]);

  // Hole list, per-hole par, and the value shown/edited for a player: the
  // in-progress local stroke on the current hole, else their stored score.
  const holeCount = round.holes.length || 18;
  const holes = Array.from({ length: holeCount }, (_, i) => i + 1);
  const parForHole = (h: number): number | undefined => round.holes[h - 1]?.par ?? undefined;
  const valueFor = (golferId: string, h: number): number => {
    if (h === round.hole && strokes[golferId] != null) return strokes[golferId];
    const p = round.players.find((x) => x.golferId === golferId);
    return p?.holes[h - 1] ?? 0;
  };
  const mergedHoles = (p: RoundScoreRow): (number | null)[] => {
    const local = strokes[p.golferId];
    const out = [...p.holes];
    if (local != null) out[round.hole - 1] = local;
    return out;
  };
  const unscored = recordable.filter((p) => strokes[p.golferId] == null);
  const pointsOn = (p: RoundScoreRow, hole: number, value: number | null | undefined): number | null =>
    stableford && stablefordCtx
      ? stablefordPoints(
          value,
          round.holes[hole - 1]?.par,
          stablefordCtx.strokeIndex[hole - 1],
          stablefordCtx.playingHcp[p.golferId] ?? 0,
        )
      : null;
  const pointsTotal = (p: RoundScoreRow): number =>
    mergedHoles(p).reduce<number>((t, v, i) => t + (pointsOn(p, i + 1, v) ?? 0), 0);
  const currentHolePoints = pointsOn(current, round.hole, strokes[current.golferId] ?? current.holes[round.hole - 1]);

  // Record a player's score for a hole. Advancing between players is manual
  // (the panel's Prev/Next or search), never automatic.
  function setStrokeFor(golferId: string, hole: number, next: number) {
    touchedRef.current.add(golferId);
    savedForHoleRef.current.delete(golferId);
    // Clear lands on 0 = "no score yet" — remove the local entry so the hole
    // reads as unscored rather than carrying a bogus 0-stroke score.
    if (next <= 0) {
      setStrokes((s) => {
        const u = { ...s };
        delete u[golferId];
        return u;
      });
      updateHoleScore(golferId, hole, null);
      clearLocalScoreEdit(golferId, hole);
      return;
    }
    markLocalScoreEdit(golferId, hole);
    setStrokes((s) => ({ ...s, [golferId]: next }));
    updateHoleScore(golferId, hole, next);
    watchSendScore({ roundId: round.id, accountId: golferId, holeNumber: hole, strokes: next });
  }

  /** Persist the current hole's unsaved scores now (on player switch). */
  function commitHole() {
    const entries = collectHoleEntries();
    for (const e of entries) updateHoleScore(e.account_id, round.hole, e.strokes);
    void persistHoleScores(entries, { alertOnReject: false });
  }

  /** Every participant's entered score for the current hole that hasn't
   *  already been confirmed saved — shared by "Save & next hole" and
   *  "End round" so leaving mid-hole never silently drops a stroke that
   *  was only ever pushed to local state / the watch. */
  function collectHoleEntries() {
    return round.players
      .filter((p) => !p.withdrawn)
      .filter((p) => !scattered || p.golferId !== selfId)
      .filter((p) => !savedForHoleRef.current.has(p.golferId))
      .map((p) => ({ account_id: p.golferId, hole_number: round.hole, strokes: strokes[p.golferId] }))
      .filter((e): e is { account_id: string; hole_number: number; strokes: number } => e.strokes != null);
  }

  /** Optimistic persistence: the store is already written (setStroke does
   *  that on every tap), so this just syncs the batch to the backend in the
   *  background — the UI never waits on it. Failures land in the offline
   *  queue for retry on reconnect. */
  async function persistHoleScores(
    entries: { account_id: string; hole_number: number; strokes: number }[],
    { alertOnReject = true }: { alertOnReject?: boolean } = {},
  ): Promise<PersistStatus> {
    if (entries.length === 0) return { status: "saved" };
    const roundId = round.id;
    try {
      await client().recordScores(roundId, entries);
      for (const e of entries) {
        // A confirmed save supersedes any older queued value for this cell.
        clearPendingScoreSave({ roundId, accountId: e.account_id, holeNumber: e.hole_number });
        clearLocalScoreEdit(e.account_id, e.hole_number);
        // Only mark saved if we're still on the same hole — a completion
        // racing a hole change must not pollute the new hole's set.
        if (currentHoleRef.current === e.hole_number) savedForHoleRef.current.add(e.account_id);
      }
      return { status: "saved" };
    } catch (err) {
      // A 4xx is the server refusing the score (e.g. the round's tee-time
      // booking was cancelled) — retrying won't help, so say why instead of
      // queuing it forever as if we were offline.
      if (isPermanentScoreRejection(err)) {
        for (const e of entries) {
          clearPendingScoreSave({ roundId, accountId: e.account_id, holeNumber: e.hole_number });
          clearLocalScoreEdit(e.account_id, e.hole_number);
        }
        const message = serverErrorMessage(err) ?? "The server rejected this score.";
        if (alertOnReject) dialog.alert("Score not saved", message);
        return { status: "rejected", message };
      }
      for (const e of entries) {
        queuePendingScoreSave({ roundId: round.id, accountId: e.account_id, holeNumber: e.hole_number, strokes: e.strokes });
      }
      return { status: "queued" };
    }
  }

  // Offline-first: any score save that failed to reach the backend is
  // queued (and persisted) rather than dropped. Retrying it is the job of
  // the app-level score sync service (features/round/score-sync.ts, mounted
  // in the root layout), so the queue drains even when this screen isn't open.

  const isLastHole = round.hole >= (round.holes.length || 18);
  // True while the last hole / "End round" is saving and completing.
  const [finishing, setFinishing] = useState(false);

  /** Optimistic "Save & next hole": scores are already in the store, so the
   *  hole advances immediately and the network sync happens in the
   *  background — no spinner, no waiting. */
  function saveAndNext() {
    if (!canAdvance) return;
    const entries = collectHoleEntries();
    for (const e of entries) updateHoleScore(e.account_id, round.hole, e.strokes);
    if (!isLastHole) void persistHoleScores(entries);
    if (isLastHole) {
      // "Complete round" is an explicit action — it must finish the round
      // on its own, regardless of whether every earlier hole ended up
      // with a saved score (a hole browsed via the scorecard but never
      // tapped is a real, legitimate gap, not something that should block
      // finishing). Completion only fires once the last hole's save has
      // settled — completing first would lock the round server-side and get
      // that final save rejected — and is awaited: offline, it's queued and
      // the score sync service completes it after the queued scores flush.
      void finishOnLastHole(entries);
    } else {
      goToHole(round.hole + 1);
      watchSyncHole();
    }
  }

  // "Save & next hole" is hard-disabled (not just nagged) while an active
  // player has no score yet — see the `disabled` prop on the button below.
  // "Complete round" (the last hole) stays gap-tolerant on purpose, see
  // saveAndNext(), so this never blocks finishing the round.
  const canAdvance = isLastHole || unscored.length === 0;

  async function finishOnLastHole(entries: { account_id: string; hole_number: number; strokes: number }[]) {
    if (finishing) return;
    const roundId = round.id;
    // Keep the parent's "all holes scored" auto-complete from racing this.
    celebratedRoundId = roundId;
    setFinishing(true);
    try {
      // The caller shows the one dialog if the final save is refused.
      const saved = await persistHoleScores(entries, { alertOnReject: false });
      if (saved.status === "rejected") {
        // Completing would lock the round without the final hole's score.
        celebratedRoundId = null;
        dialog.alert(
          "Round not completed",
          `The last hole's score wasn't saved: ${saved.message.replace(/[.\s]+$/, "")}. The round is still open — fix the score and try again.`,
          undefined,
          { tone: "danger" },
        );
        return;
      }
      const outcome = await completeRoundOrQueue(roundId, { queueOnFailure: true });
      if (outcome.status === "rejected") {
        celebratedRoundId = null;
        dialog.alert("Couldn't complete round", outcome.message, undefined, { tone: "danger" });
        return;
      }
      if (outcome.status === "queued") {
        dialog.alert(
          "Saved on this phone",
          "You're offline, so the round will be completed automatically once your scores sync.",
          undefined,
          { tone: "warning" },
        );
      }
      onComplete();
    } finally {
      setFinishing(false);
    }
  }

  /** "End round" from the menu: confirm, save the current hole, then
   *  complete the round on the server (the same path as finishing the last
   *  hole). If that can't happen right now the round stays active here —
   *  it's never cleared locally while still open on the server. */
  async function endRound() {
    if (finishing) return;
    const ok = await dialog.confirm({
      title: "End round?",
      message: "This saves the current hole and completes the round. Scores can't be changed afterwards.",
      confirmText: "End round",
      cancelText: "Keep playing",
      destructive: true,
    });
    if (!ok) return;
    const roundId = round.id;
    const entries = collectHoleEntries();
    for (const e of entries) updateHoleScore(e.account_id, round.hole, e.strokes);
    const previousCelebrated = celebratedRoundId;
    celebratedRoundId = roundId;
    setFinishing(true);
    try {
      const saved = await persistHoleScores(entries, { alertOnReject: false });
      if (saved.status === "rejected") {
        celebratedRoundId = previousCelebrated;
        dialog.alert(
          "Round not ended",
          `The current hole's score wasn't saved: ${saved.message.replace(/[.\s]+$/, "")}. The round is still open.`,
          undefined,
          { tone: "danger" },
        );
        return;
      }
      const outcome = await completeRoundOrQueue(roundId, { queueOnFailure: false });
      if (outcome.status === "completed") {
        clearActiveRound();
        router.replace("/player");
        return;
      }
      celebratedRoundId = previousCelebrated;
      dialog.alert(
        "Round not ended",
        outcome.status === "rejected"
          ? outcome.message
          : "We couldn't reach the server, so the round is still active. Your scores are saved on this phone — try ending it again when you're back online.",
        undefined,
        { tone: outcome.status === "rejected" ? "danger" : "warning" },
      );
    } finally {
      setFinishing(false);
    }
  }

  const panelPlayers: PanelPlayer[] = recordable.map((p) => ({ id: p.golferId, name: p.name }));

  const roundOptions = (
    <IconButton
      icon={MoreVertical}
      label="Round options"
      onPress={() =>
        dialog.alert(round.name, round.format, [
          { text: "Full scoreboard", onPress: () => router.push("/player/scoreboard") },
          {
            text: "Round settings",
            onPress: () => router.push({ pathname: "/player/round-settings", params: { roundId: round.id } }),
          },
          { text: "End round", style: "destructive", onPress: () => void endRound() },
          { text: "Cancel", style: "cancel" },
        ])
      }
      background="rgba(255,255,255,0.14)"
      color={semantic.colors.textInverse}
    />
  );

  // Running score under the current player's name: Stableford points (this
  // hole + total) for a Stableford round, otherwise the score to par so far.
  const currentExtra = stableford ? (
    <Text variant="eyebrow" font="display" style={{ color: semantic.colors.brand, textTransform: "uppercase" }}>
      {currentHolePoints != null ? `${currentHolePoints} pt${currentHolePoints === 1 ? "" : "s"} this hole` : "Points: enter a score"} · {pointsTotal(current)} total
    </Text>
  ) : (
    <Text variant="eyebrow" font="display" style={{ color: semantic.colors.brand, textTransform: "uppercase" }}>
      Today {toParLabel(toParOf(currentWithLocal, round.holes))}
    </Text>
  );

  const footer = (
    <BottomAction
      hint={
        !isLastHole && unscored.length > 0
          ? `Waiting on ${unscored.map((p) => p.name.split(" ")[0]).join(", ")}`
          : undefined
      }
    >
      <Button
        label={isLastHole ? "Complete round" : "Save & next hole"}
        icon={ChevronRight}
        disabled={!canAdvance || finishing}
        loading={finishing}
        onPress={saveAndNext}
        hitSlop={{ top: 10, bottom: 8, left: 16, right: 16 }}
      />
    </BottomAction>
  );

  // Scattered round with nobody else to record for: the panel would only
  // offer self-entry (which the backend rejects), so explain instead.
  if (recordable.length === 0) {
    return (
      <Screen background="brand" statusBar="light" scroll={false}>
        <View style={{ flex: 1, backgroundColor: semantic.colors.background, alignItems: "center", justifyContent: "center", paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
          <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textAlign: "center" }}>
            Scattered scoring needs a teammate
          </Text>
          <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
            In scattered mode you record for other players, and a teammate records your score. Add another player to start recording.
          </Text>
          <Button tone="outline" label="Back" onPress={onBack} />
        </View>
      </Screen>
    );
  }

  return (
    <Screen background="brand" statusBar="light" scroll={false} footer={footer}>
      <HoleScoringPanel
        players={panelPlayers}
        holes={holes}
        parFor={parForHole}
        valueFor={valueFor}
        onChange={setStrokeFor}
        currentId={current.golferId}
        onSelectPlayer={setCurrentId}
        hole={round.hole}
        onSelectHole={(h) => {
          if (h !== round.hole) {
            goToHole(h);
            watchSyncHole();
          }
        }}
        onCommit={commitHole}
        eyebrow={round.name}
        onBack={onBack}
        headerRight={roundOptions}
        currentExtra={currentExtra}
      />
    </Screen>
  );
}
