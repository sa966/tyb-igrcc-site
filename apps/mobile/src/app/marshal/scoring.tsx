import React, { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { Redirect, router } from "expo-router";
import { ArrowRight, TriangleAlert, Users } from "lucide-react-native";
import { BottomAction, Button, EmptyState, ScreenHero, Text, dialog, haptic } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import type { RoundScorecard, RoundWithScores } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { getMarshalRound } from "../../features/marshal/store";
import { useUnsavedScoresGuard } from "../../features/marshal/use-unsaved-scores-guard";
import { RoleScreen } from "../../components/role-screen";
import { HoleScoringPanel } from "../../features/round/HoleScoringPanel";
import { errorText } from "../../lib/errors";

export default function MarshalScoringScreen() {
  const { workspace } = useAuth();
  const round = useMemo(() => getMarshalRound(), []);
  const [board, setBoard] = useState<RoundWithScores | null>(null);
  const [scorecard, setScorecard] = useState<RoundScorecard | null>(null);
  const [strokes, setStrokes] = useState<Record<string, Record<number, number>>>({});
  const [currentId, setCurrentId] = useState("");
  const [hole, setHole] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Cells ("accountId:hole") the marshal changed since the card was loaded —
  // only these are sent on save, so re-saving never resubmits (and
  // overwrites) scores someone else entered in the meantime.
  const [dirty, setDirty] = useState<Set<string>>(() => new Set());

  const holeCount = round?.hole_count ?? board?.hole_count ?? scorecard?.holes.length ?? 18;
  const holes = useMemo(() => Array.from({ length: holeCount }, (_, i) => i + 1), [holeCount]);

  async function load() {
    if (!round) return;
    try {
      const [b, s] = await Promise.all([
        client().getRoundWithScores(round.id),
        client().getRoundScorecard(round.id),
      ]);
      setError(null);
      setBoard(b);
      setScorecard(s);
      // Seed the working card from the server's hole-by-hole scores.
      const map: Record<string, Record<number, number>> = {};
      for (const p of b?.participants ?? []) {
        map[p.account_id] = {};
        for (const sc of p.scores ?? []) {
          map[p.account_id][sc.hole_number] = sc.strokes;
        }
      }
      setStrokes(map);
      setDirty(new Set());
    } catch (e) {
      setBoard(null);
      setError(errorText(e, "Failed to load round"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // load() only sets state after its network call resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round?.id]);

  // Unsaved card edits must never be dropped by leaving the screen (back,
  // tab switch). `saveScores` is a hoisted function declaration below; the
  // guard only calls it while there are edits, i.e. from a full render.
  useUnsavedScoresGuard(dirty.size > 0 && !(board?.is_complete ?? false), saveScores);

  // The picked round lives in memory; after an app restart there's none.
  if (!round) return <Redirect href="/marshal" />;

  const goBack = () => (router.canGoBack() ? router.back() : router.replace("/marshal"));
  const eyebrow = `${round.code ?? round.id.slice(-6).toUpperCase()} · ${round.name}`;

  const players = board?.participants ?? [];
  const parFor = (hole: number) => scorecard?.holes.find((h) => h.hole_number === hole)?.par;
  const maxThru = players.reduce<number>((m, p) => Math.max(m, p.thru ?? 0), 0);
  const complete = board?.is_complete ?? false;

  // Open on the first player and the first hole still to play.
  const activeId = currentId || players[0]?.account_id || "";
  const activeHole = hole || Math.min(maxThru + 1, holeCount);

  const setCell = (accountId: string, hole: number, value: number) => {
    setStrokes((prev) => ({ ...prev, [accountId]: { ...prev[accountId], [hole]: value } }));
    setDirty((prev) => new Set(prev).add(`${accountId}:${hole}`));
  };

  /** Saves the marshal's edited cells. Resolves true when there's nothing
   *  left unsaved (saved, or no changes), false when the save didn't happen. */
  async function saveScores(): Promise<boolean> {
    if (!round) return false;
    const entries = players
      .flatMap((p) =>
        holes
          .filter((h) => dirty.has(`${p.account_id}:${h}`))
          .map((h) => ({ account_id: p.account_id, hole_number: h, strokes: strokes[p.account_id]?.[h] ?? 0 }))
          .filter((e) => e.strokes > 0),
      );
    if (entries.length === 0) {
      setMessage(dirty.size > 0 ? "Enter at least one score before saving." : "No changes to save.");
      return dirty.size === 0;
    }
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      await client().recordScores(round.id, entries);
      await load();
      setMessage(`Saved ${entries.length} score${entries.length === 1 ? "" : "s"}.`);
      return true;
    } catch (e) {
      setError(errorText(e, "Save failed"));
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function completeRound() {
    if (!round || completing) return;
    const ok = await dialog.confirm({
      title: "Complete round?",
      message:
        dirty.size > 0
          ? "Unsaved scores on this card will be saved first. Completing locks the round — scores can't be changed afterwards."
          : "Completing locks the round — scores can't be changed afterwards.",
      confirmText: "Complete round",
      tone: "warning",
    });
    if (!ok) return;
    setCompleting(true);
    setError(null);
    try {
      // Save pending edits first; never lock the round over unsaved strokes.
      if (dirty.size > 0) {
        const saved = await saveScores();
        if (!saved) {
          setError((prev) => prev ?? "Scores couldn't be saved, so the round wasn't completed.");
          return;
        }
      }
      await client().completeRound(round.id);
      haptic.success();
      await load();
    } catch (e) {
      setError(errorText(e, "Failed to complete round"));
    } finally {
      setCompleting(false);
    }
  }

  const ready = !loading && players.length > 0;

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="find"
      scroll={false}
      statusBar="light"
      background="brand"
      footer={
        ready ? (
          complete ? (
            <BottomAction hint="This round is complete and locked for scoring.">
              <Button tone="outline" label="Back to rounds" onPress={goBack} />
            </BottomAction>
          ) : (
            <BottomAction hint="Tap a score for each player, then save.">
              <Button
                tone="accent"
                icon={ArrowRight}
                label={activeHole < holeCount ? `Save hole ${activeHole}` : "Save & finish round"}
                loading={saving || completing}
                onPress={async () => {
                  // Last hole: completeRound saves pending scores, confirms, then locks the round.
                  if (activeHole >= holeCount) return void completeRound();
                  if (await saveScores()) {
                    setHole(activeHole + 1);
                    setCurrentId(players[0]?.account_id ?? "");
                  }
                }}
              />
            </BottomAction>
          )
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
              <Text variant="caption" tone="danger">{error}</Text>
            ) : message ? (
              <Text variant="caption" tone="textMuted">{message}</Text>
            ) : null
          }
          players={players.map((p) => ({ id: p.account_id, name: p.name || "Player" }))}
          holes={holes}
          parFor={parFor}
          valueFor={(id, h) => strokes[id]?.[h] ?? 0}
          onChange={setCell}
          currentId={activeId}
          onSelectPlayer={setCurrentId}
          hole={activeHole}
          onSelectHole={setHole}
          disabled={complete}
        />
      ) : (
        <ScreenHero eyebrow="Marshal" title={round.name} subtitle={round.code ?? undefined} onBack={goBack} backLabel="Back to rounds">
          {loading ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
              <ActivityIndicator size="small" color={semantic.colors.brand} />
              <Text variant="body" tone="textMuted">Loading scores…</Text>
            </View>
          ) : error ? (
            <EmptyState icon={TriangleAlert} iconTone="muted" title={error} action={{ label: "Try again", onPress: () => void load() }} />
          ) : (
            <EmptyState icon={Users} iconTone="muted" title="No participants in this round." />
          )}
        </ScreenHero>
      )}
    </RoleScreen>
  );
}
