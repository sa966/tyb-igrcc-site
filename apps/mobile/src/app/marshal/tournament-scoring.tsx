import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Redirect, router } from "expo-router";
import {
  Check,
  Save,
  TriangleAlert,
  Users,
} from "lucide-react-native";
import {
  BottomAction,
  Button,
  EmptyState,
  ScreenHero,
  Text,
} from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import type {
  RoundScorecard,
  RoundScoreParticipant,
  RoundWithScores,
  TournamentScoringDashboard,
} from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { createScoreSocket } from "../../lib/ws";
import { haptics } from "../../lib/haptics";
import { getMarshalTournament } from "../../features/marshal/tournament-store";
import { RoleScreen } from "../../components/role-screen";
import { HoleScoringPanel } from "../../features/round/HoleScoringPanel";
import {
  flushScoreQueue,
  loadScoreQueue,
  pendingCountForRound,
  pendingForRound,
  queueScore,
  subscribeScoreQueue,
} from "../../features/marshal/score-queue";
import { useConnectivity } from "../../lib/use-connectivity";
import { errorText } from "../../lib/errors";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

/** How often to pull score events when the socket is not connected. */
const FALLBACK_POLL_MS = 20_000;

/**
 * Every golfer account this scorer may write scores for.
 *
 * `GET /tournaments/{id}/scoring-dashboard/` splits the approved scope across
 * two arrays and they are NOT interchangeable:
 *   - `targets.players` — populated for `tournament` and `player` scopes.
 *   - `targets.teams`   — one row per *team member* for `team` scopes, keyed by
 *                         `player_account_id`, not `account_id`
 *                         (repository.get_tournament_team_scope_targets).
 *
 * Reading only `targets.players` makes a team-scoped marshal see an empty
 * card, so both arrays have to be unioned and normalised.
 */
function permittedAccountIdsForDashboard(
  dashboard: TournamentScoringDashboard | null,
): Set<string> {
  const ids = new Set<string>();
  for (const p of dashboard?.targets?.players ?? []) {
    if (p?.account_id) ids.add(p.account_id);
  }
  for (const m of dashboard?.targets?.teams ?? []) {
    const id = m?.player_account_id ?? m?.account_id;
    if (id) ids.add(id);
  }
  return ids;
}

/**
 * Tournament scoring for marshals/officials.
 *
 * Two things distinguish this from casual round scoring:
 *
 * 1. The card only shows golfers the backend has approved me to score for,
 *    resolved from `GET /tournaments/{id}/scoring-dashboard/` (which already
 *    narrows confirmed participants by my approved `tournament`/`team`/`player`
 *    scopes). Entry is re-validated server-side on submit, so a stale phone
 *    cannot widen its own scope.
 * 2. Submits to the tournament entry endpoint against the round's `round_id`,
 *    and listens on the tournament scoreboard channel so concurrent edits from
 *    other scorers land without a manual refresh.
 */
export default function MarshalTournamentScoringScreen() {
  const { workspace } = useAuth();
  const selection = useMemo(() => getMarshalTournament(), []);

  const [board, setBoard] = useState<RoundWithScores | null>(null);
  const [scorecard, setScorecard] = useState<RoundScorecard | null>(null);
  const [dashboard, setDashboard] = useState<TournamentScoringDashboard | null>(null);
  const [strokes, setStrokes] = useState<Record<string, Record<number, number>>>({});
  const [currentId, setCurrentId] = useState("");
  const [hole, setHole] = useState(0);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [, setLive] = useState(false);
  const { isConnected } = useConnectivity();
  // Scores waiting to reach the server. They live in a persisted outbox
  // (see score-queue.ts), so nothing is lost if the signal drops or the app closes.
  const [queued, setQueued] = useState(0);
  const [saving, setSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);
  const savedTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  /** Guards the scoreboard refetch so websocket bursts cannot stack requests. */
  const refreshing = useRef(false);

  const tournamentId = selection?.tournamentId ?? "";
  const roundId = selection?.round.round_id ?? "";

  const holeCount =
    selection?.round.holes_per_round ?? board?.hole_count ?? scorecard?.holes.length ?? 18;
  const holes = useMemo(() => Array.from({ length: holeCount }, (_, i) => i + 1), [holeCount]);

  /** The scorer's scope and the card's pars change rarely: fetch them once per visit. */
  const staticLoaded = useRef(false);
  const cacheKey = `tyb.marshal.round-cache.v1:${roundId}`;

  const applyBoard = useCallback(
    (b: RoundWithScores | null, dash: TournamentScoringDashboard | null) => {
      // Seed the working card from server scores. A whole-field marshal seeds
      // every participant; otherwise only the golfers in the approved scope.
      const whole = dash?.targets?.tournament_scope === true;
      const permitted = permittedAccountIdsForDashboard(dash);
      const map: Record<string, Record<number, number>> = {};
      for (const p of b?.participants ?? []) {
        if (!whole && !permitted.has(p.account_id)) continue;
        map[p.account_id] = {};
        for (const sc of p.scores ?? []) map[p.account_id][sc.hole_number] = sc.strokes;
      }
      // Scores still in the outbox are newer than anything the server has.
      const pending = pendingForRound(roundId);
      for (const [accountId, holesMap] of Object.entries(pending)) {
        map[accountId] = { ...map[accountId], ...holesMap };
      }
      setStrokes(map);
    },
    [roundId],
  );

  const load = useCallback(async () => {
    if (!tournamentId || !roundId) return;
    if (refreshing.current) return;
    refreshing.current = true;
    try {
      await loadScoreQueue();
      // One lean request; older servers without it fall back to the three
      // generic reads, fetched together rather than one after another.
      let b: RoundWithScores;
      let dash: TournamentScoringDashboard | null;
      let s: RoundScorecard | null;
      try {
        const sheet = await client().getMarshalScoringSheet(tournamentId, roundId);
        b = sheet.board;
        dash = sheet.dashboard;
        s = { holes: sheet.holes } as unknown as RoundScorecard;
      } catch (e) {
        const status = (e as { response?: { status?: number } })?.response?.status;
        if (status !== 404 && status !== 405) throw e;
        const needStatic = !staticLoaded.current;
        [b, dash, s] = await Promise.all([
          client().getRoundWithScores(roundId),
          needStatic ? client().getTournamentScoringDashboard(tournamentId) : Promise.resolve(null),
          needStatic ? client().getRoundScorecard(roundId) : Promise.resolve(null),
        ]);
      }
      const nextDash = dash ?? dashboardRef.current;
      if (dash) {
        staticLoaded.current = true;
        dashboardRef.current = dash;
        setDashboard(dash);
      }
      if (s) setScorecard(s);
      setError(null);
      setBoard(b);
      applyBoard(b, nextDash);
      void AsyncStorage.setItem(
        cacheKey,
        JSON.stringify({ b, dash: nextDash, s: s ?? scorecardRef.current }),
      ).catch(() => {});
      if (s) scorecardRef.current = s;
    } catch (e) {
      // Offline or slow with something already on screen: keep working from it.
      if (!dashboardRef.current) setError(errorText(e, "Failed to load round"));
    } finally {
      refreshing.current = false;
      setLoading(false);
    }
  }, [tournamentId, roundId, applyBoard, cacheKey]);

  const dashboardRef = useRef<TournamentScoringDashboard | null>(null);
  const scorecardRef = useRef<RoundScorecard | null>(null);

  // Paint the last copy of this round straight away; the network refresh
  // below then replaces it.
  useEffect(() => {
    if (!roundId) return;
    let cancelled = false;
    void Promise.all([AsyncStorage.getItem(cacheKey), loadScoreQueue()])
      .then(([raw]) => {
        if (cancelled || !raw || dashboardRef.current) return;
        const c = JSON.parse(raw) as { b: RoundWithScores; dash: TournamentScoringDashboard; s: RoundScorecard | null };
        if (!c?.dash) return;
        dashboardRef.current = c.dash;
        scorecardRef.current = c.s;
        setDashboard(c.dash);
        setBoard(c.b);
        if (c.s) setScorecard(c.s);
        applyBoard(c.b, c.dash);
        setLoading(false);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [roundId, cacheKey, applyBoard]);

  // Outbox status for the footer.
  useEffect(() => {
    if (!roundId) return;
    const sync = () => setQueued(pendingCountForRound(roundId));
    sync();
    return subscribeScoreQueue(sync);
  }, [roundId]);

  /** Pushes the outbox; safe to call any time, never blocks the card. */
  const syncNow = useCallback(async () => {
    if (!roundId) return null;
    const result = await flushScoreQueue(roundId);
    if (result.rejected) setError(result.rejected);
    else if (result.remaining === 0) setError(null);
    return result;
  }, [roundId]);

  /** The Save button: push everything to the API now and stay on the card. */
  const flashSaved = useCallback(() => {
    setJustSaved(true);
    if (savedTimer.current) clearTimeout(savedTimer.current);
    savedTimer.current = setTimeout(() => setJustSaved(false), 1600);
  }, []);

  const saveNow = useCallback(async () => {
    haptics.press();
    setSaving(true);
    setMessage(null);
    try {
      const result = await syncNow();
      if (result && !result.rejected) {
        // Saved — either synced to the server or safely kept on the phone.
        haptics.success();
        flashSaved();
        setMessage(
          result.remaining === 0
            ? "Saved. All scores are synced."
            : "No connection. Scores are kept on this phone and will sync automatically.",
        );
      } else if (result && result.rejected) {
        haptics.error();
      }
    } finally {
      setSaving(false);
    }
  }, [syncNow, flashSaved]);

  // Send soon after each tap (batching quick taps), when the signal returns,
  // and on a timer while anything is still waiting.
  const flushTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scheduleFlush = useCallback(() => {
    if (flushTimer.current) clearTimeout(flushTimer.current);
    flushTimer.current = setTimeout(() => void syncNow(), 600);
  }, [syncNow]);
  useEffect(
    () => () => {
      if (flushTimer.current) clearTimeout(flushTimer.current);
    },
    [],
  );
  useEffect(() => {
    if (isConnected && queued > 0) scheduleFlush();
  }, [isConnected, queued > 0, scheduleFlush]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (queued === 0) return;
    const t = setInterval(() => void syncNow(), 15_000);
    return () => clearInterval(t);
  }, [queued > 0, syncNow]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!tournamentId || !roundId) {
      setLoading(false);
      return;
    }
    void load();
  }, [tournamentId, roundId, load]);
  // Safe alongside score entry: load keeps scores still in the outbox.
  useAutoRefresh(load);

  // Realtime: another scorer saving on this tournament pushes a scoreboard
  // refresh on `tournament:<id>:scoreboard`. Debounced so a burst of score
  // writes coalesces into one refetch, and polled as a fallback when the
  // socket cannot connect.
  useEffect(() => {
    if (!tournamentId || !roundId) return;
    let cancelled = false;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;

    const socket = (async () => {
      // The socket fetches a fresh access token itself on every (re)connect.
      if (cancelled) return null;
      const s = createScoreSocket({
        onStateChange: (state) => setLive(state === "open"),
        onEvent: (event) => {
          if (event.type !== "tournament_scoreboard_update") return;
          if (debounceTimer) clearTimeout(debounceTimer);
          debounceTimer = setTimeout(() => void load(), 500);
        },
      });
      s.open();
      s.subscribe(`tournament:${tournamentId}:scoreboard`);
      return s;
    })();

    const poll = setInterval(() => {
      void load();
    }, FALLBACK_POLL_MS);

    return () => {
      cancelled = true;
      clearInterval(poll);
      if (debounceTimer) clearTimeout(debounceTimer);
      void socket.then((s) => s?.close());
    };
  }, [tournamentId, roundId, load]);

  /**
   * Only golfers that are BOTH in the backend's approved scoring scope AND
   * actually in this round. No synthetic rows: if a permitted player has no
   * participant record for the round, there is no score target to write
   * against, so they are simply not shown.
   */
  const permittedAccountIds: Set<string> = useMemo(
    () => permittedAccountIdsForDashboard(dashboard),
    [dashboard],
  );

  // Whole-field scope: the backend approved this marshal to score every golfer
  // in the tournament, so the assigned-only filter is relaxed.
  const wholeField = dashboard?.targets?.tournament_scope === true;

  // Holes this marshal may score. null/empty from the dashboard means all holes;
  // otherwise entry is restricted to exactly these hole numbers.
  const allowedHoles: number[] = useMemo(() => {
    const raw = dashboard?.targets?.allowed_holes;
    return raw && raw.length > 0 ? raw : [];
  }, [dashboard]);

  const players: RoundScoreParticipant[] = useMemo(
    () =>
      wholeField
        ? (board?.participants ?? [])
        : (board?.participants ?? []).filter((p) => permittedAccountIds.has(p.account_id)),
    [board, permittedAccountIds, wholeField],
  );

  // The picked round lives in memory; after an app restart there's none.
  if (!selection) return <Redirect href="/marshal" />;


  const parFor = (hole: number) =>
    scorecard?.holes.find((h) => h.hole_number === hole)?.par ??
    board?.scorecard?.holes.find((h) => h.hole_number === hole)?.par;

  const maxThru = players.reduce<number>((m, p) => Math.max(m, p.thru ?? 0), 0);

  // The holes this marshal may actually score, in round order: the allowed set
  // when hole-restricted, otherwise every hole of the round.
  const scorableHoles =
    allowedHoles.length > 0 ? holes.filter((h) => allowedHoles.includes(h)) : holes;

  // Open on the first golfer and the first scorable hole still to play.
  const activeId = currentId || players[0]?.account_id || "";
  const preferredHole = Math.min(maxThru + 1, holeCount);
  const defaultHole = scorableHoles.includes(preferredHole)
    ? preferredHole
    : scorableHoles[0] ?? preferredHole;
  const activeHole = hole || defaultHole;

  /** Prev / Next: send what is queued immediately instead of waiting out the debounce. */
  const commitNow = () => {
    if (flushTimer.current) clearTimeout(flushTimer.current);
    void syncNow();
  };

  const setCell = (accountId: string, hole: number, value: number) => {
    // Optimistic: the card updates now; the outbox delivers it when it can.
    setStrokes((prev) => ({ ...prev, [accountId]: { ...prev[accountId], [hole]: value } }));
    setMessage(null);
    setJustSaved(false);
    haptics.tap();
    queueScore({ tournamentId, roundId, accountId, hole, strokes: value });
    scheduleFlush();
  };

  const syncHint = queued > 0
      ? isConnected
        ? `Syncing ${queued} score${queued === 1 ? "" : "s"}…`
        : `Offline · ${queued} score${queued === 1 ? "" : "s"} saved on this phone, will sync`
      : "All scores saved";

  const goBack = () => (router.canGoBack() ? router.back() : router.replace("/marshal"));
  const eyebrow = `${selection.tournamentName} · Round ${selection.round.round_number}`;
  const ready = !loading && players.length > 0;

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="tournaments"
      hideTabBar
      scroll={false}
      statusBar="light"
      background="brand"
      footer={
        ready ? (
          <BottomAction hint={syncHint}>
            <Button tone="accent" icon={justSaved ? Check : Save} label={saving ? "Saving…" : justSaved ? "Saved" : "Save"} loading={saving} onPress={() => void saveNow()} />
          </BottomAction>
        ) : undefined
      }
    >
      {ready ? (
        <HoleScoringPanel
          eyebrow={eyebrow}
          onBack={goBack}
          backLabel="Back to rounds"
          notice={
            error ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
                <TriangleAlert size={14} strokeWidth={2.4} color={semantic.colors.danger} />
                <Text variant="caption" tone="danger" style={{ flex: 1 }}>{error}</Text>
              </View>
            ) : message ? (
              <Text variant="caption" tone="textMuted">{message}</Text>
            ) : null
          }
          players={players.map((p) => ({ id: p.account_id, name: p.name || "Player", teeTime: p.tee_time ?? null, position: p.draw_position ?? null }))}
          holes={holes}
          parFor={parFor}
          valueFor={(id, h) => strokes[id]?.[h] ?? 0}
          onChange={setCell}
          currentId={activeId}
          onSelectPlayer={setCurrentId}
          onCommit={commitNow}
          hole={activeHole}
          onSelectHole={setHole}
          allowedHoles={allowedHoles}
        />
      ) : (
        <ScreenHero eyebrow="Marshal" title={selection.tournamentName} subtitle={`Round ${selection.round.round_number}`} onBack={goBack} backLabel="Back to rounds">
          {loading ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
              <ActivityIndicator size="small" color={semantic.colors.brand} />
              <Text variant="body" tone="textMuted">Loading round…</Text>
            </View>
          ) : error ? (
            <EmptyState icon={TriangleAlert} iconTone="muted" title={error} action={{ label: "Try again", onPress: () => void load() }} />
          ) : (
            <EmptyState
              icon={Users}
              iconTone="muted"
              title={
                wholeField
                  ? "No golfers have joined this round yet."
                  : "No golfers are assigned to you yet. An official needs to give you scoring access."
              }
            />
          )}
        </ScreenHero>
      )}
    </RoleScreen>
  );
}