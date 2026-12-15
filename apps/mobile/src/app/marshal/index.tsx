import React, { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { ListChecks, Search, Trophy } from "lucide-react-native";
import { EmptyState, Field, ListRow, Text } from "@tyb/ui-native";
import { fontSize, radius, semantic, spacing, wideTrackingFor } from "@tyb/tokens";
import type { MyTournamentRegistrationRound, Round } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { setMarshalRound } from "../../features/marshal/store";
import { setMarshalTournament } from "../../features/marshal/tournament-store";
import { RoleScreen } from "../../components/role-screen";
import { WorkspaceSwitchButton } from "../../components/workspace-switch-button";
import { Entrance } from "../../features/marshal/motion";
import { dateLabel } from "../../features/player/home-data";
import { clubTodayISO, formatTeeTime } from "../../lib/club-time";
import { holeTypeLabel, roundDisplayName } from "../../lib/labels";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

const SCORER_ROLES = ["marshal", "official"];

type TournamentRow = { tournamentId: string; tournamentName: string; round: MyTournamentRegistrationRound };

function openRound(r: Round) {
  setMarshalRound(r);
  router.push("/marshal/scoring");
}

function openTournamentRound(t: TournamentRow) {
  setMarshalTournament({ tournamentId: t.tournamentId, tournamentName: t.tournamentName, round: t.round });
  router.push("/marshal/tournament-scoring");
}

const matches = (q: string, ...fields: (string | null | undefined)[]) =>
  !q || fields.some((f) => (f ?? "").toLowerCase().includes(q));

function roundMeta(r: Round): string {
  const code = r.code ?? r.id.slice(-6).toUpperCase();
  const tee = formatTeeTime(r.start_time);
  return [code, holeTypeLabel(r.hole_type, r.hole_count), tee || null, r.start_date ? dateLabel(r.start_date) : null]
    .filter(Boolean)
    .join(" · ");
}

/** The marshal's rounds, loaded on open: rounds of tournaments they marshal,
 *  then every round in play today. The code box filters both lists; a code
 *  not in them (an older round) is looked up on the server. */
export default function MarshalFindScreen() {
  const { workspace } = useAuth();
  const [code, setCode] = useState("");
  const [mine, setMine] = useState<TournamentRow[]>([]);
  const [today, setToday] = useState<Round[]>([]);
  const [lookup, setLookup] = useState<Round[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const day = clubTodayISO();
    const [regs, active] = await Promise.all([
      client().getMyTournamentRegistrations(SCORER_ROLES).catch(() => null),
      client().getRoundsAll({ is_complete: false, start_date: day, end_date: day }).catch(() => null),
    ]);
    setError(regs === null && active === null ? "Couldn't load rounds. Pull down to retry." : null);
    setMine(
      (regs ?? [])
        .filter((r) => r.registration_status === "confirmed")
        .flatMap((r) =>
          (r.tournament_rounds ?? [])
            .filter((tr) => !tr.is_complete)
            .map((tr) => ({ tournamentId: r.tournament_id, tournamentName: r.tournament_name ?? "Tournament", round: tr })),
        ),
    );
    setToday(active ?? []);
    setLoading(false);
  }, []);

  // On every focus: completing a round on the scoring screen drops it from these lists.
  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);
  useAutoRefresh(load);

  const q = code.trim().toLowerCase();
  const mineShown = useMemo(
    () => mine.filter((t) => matches(q, t.tournamentName, t.round.round_name, t.round.round_id)),
    [mine, q],
  );
  const tournamentRoundIds = useMemo(() => new Set(mine.map((t) => t.round.round_id)), [mine]);
  const todayShown = useMemo(
    () => today.filter((r) => !tournamentRoundIds.has(r.id) && matches(q, r.name, r.code, r.id)),
    [today, q, tournamentRoundIds],
  );

  // Enter on a code that isn't in the lists: look it up (e.g. an older round).
  async function lookUp() {
    if (!q || mineShown.length || todayShown.length) return;
    try {
      setLookup(await client().getRoundsAll({ code: code.trim() }));
    } catch {
      setLookup([]);
    }
  }

  const heading = (label: string) => (
    <Text
      variant="eyebrow"
      font="display"
      style={{ color: semantic.colors.textMuted, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm), marginTop: spacing.smd }}
    >
      {label}
    </Text>
  );

  const nothing = !loading && !mineShown.length && !todayShown.length;

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="find"
      statusBar="light"
      background="brand"
      scroll={false}
      banner={
        <View style={{ backgroundColor: semantic.colors.brand, paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <Text variant="eyebrow" font="display" style={{ color: semantic.colors.textInverseSoft, textTransform: "uppercase", letterSpacing: wideTrackingFor(fontSize.sm) }}>
              Marshal
            </Text>
            <WorkspaceSwitchButton workspace={workspace} />
          </View>
          <Text variant="display" style={{ color: semantic.colors.textInverse, marginTop: spacing.xs }}>Rounds</Text>
          <Text variant="caption" tone="textInverseMuted" style={{ marginTop: spacing.xs }}>
            Your tournament rounds and every round in play today.
          </Text>
        </View>
      }
    >
      <ScrollView
        style={{ flex: 1, backgroundColor: semantic.colors.background, borderTopLeftRadius: radius.xl4, borderTopRightRadius: radius.xl4 }}
        contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.mdg }}
        keyboardShouldPersistTaps="handled"
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              void load().finally(() => setRefreshing(false));
            }}
          />
        }
      >
        <Field
          icon={Search}
          label="Round code"
          value={code}
          onChangeText={(v) => {
            setCode(v);
            setLookup(null);
          }}
          placeholder="Filter by code or name"
          autoCapitalize="characters"
          autoCorrect={false}
          returnKeyType="search"
          onSubmitEditing={() => void lookUp()}
        />

        {error ? <Text variant="caption" tone="danger">{error}</Text> : null}
        {loading ? <Text variant="body" tone="textMuted">Loading rounds…</Text> : null}

        {mineShown.length ? (
          <>
            {heading("My tournament rounds")}
            {mineShown.map((t, i) => (
              <Entrance key={t.round.id} index={i}>
                <ListRow
                  icon={Trophy}
                  title={t.tournamentName}
                  meta={[
                    `Round ${t.round.round_number}`,
                    t.round.round_date ? dateLabel(t.round.round_date) : null,
                    formatTeeTime(t.round.start_time) || null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  onPress={() => openTournamentRound(t)}
                />
              </Entrance>
            ))}
          </>
        ) : null}

        {todayShown.length ? (
          <>
            {heading("Active rounds today")}
            {todayShown.map((r, i) => (
              <Entrance key={r.id} index={mineShown.length + i}>
                <ListRow
                  icon={ListChecks}
                  title={roundDisplayName(r.name)}
                  meta={roundMeta(r)}
                  status={{ tone: r.is_complete ? "muted" : "online", label: r.is_complete ? "Complete" : "In play" }}
                  onPress={() => openRound(r)}
                />
              </Entrance>
            ))}
          </>
        ) : null}

        {lookup?.length ? (
          <>
            {heading("Found by code")}
            {lookup.map((r, i) => (
              <Entrance key={r.id} index={i}>
                <ListRow
                  icon={ListChecks}
                  title={roundDisplayName(r.name)}
                  meta={roundMeta(r)}
                  status={{ tone: r.is_complete ? "muted" : "online", label: r.is_complete ? "Complete" : "In play" }}
                  onPress={() => openRound(r)}
                />
              </Entrance>
            ))}
          </>
        ) : null}

        {nothing && !lookup?.length ? (
          <EmptyState
            icon={ListChecks}
            iconTone="muted"
            title={q ? "No round matches that code" : "No rounds in play today"}
            hint={q ? "Press search on the keyboard to look up an older round." : undefined}
          />
        ) : null}
      </ScrollView>
    </RoleScreen>
  );
}
