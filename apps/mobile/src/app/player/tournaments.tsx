import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, View } from "react-native";
import { router } from "expo-router";
import { Trophy, TriangleAlert } from "lucide-react-native";
import {
  BottomAction,
  Button,
  Chip,
  EmptyState,
  Text,
} from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { MyTournamentRegistration, Tournament } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { dateRangeLabel, isRegistrationOpen, tournamentFormatLabel, tournamentStatusLabel } from "../../lib/labels";
import { errorText } from "../../lib/errors";
import { qk, useAllTournaments, useMyRegistrations, useRefetchStaleOnFocus } from "../../lib/queries";
import { queryClient } from "../../lib/query-client";

function statusTone(status: string): "online" | "muted" | "brand" {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "in_progress" || s === "open_registration") return "online";
  if (s === "completed" || s === "cancelled") return "muted";
  return "brand";
}

/**
 * Player tournament hub. Lists tournaments that are open to players plus the
 * ones I am registered for, so a player can register, see their status, and
 * open live standings without touching the management console.
 */
export default function PlayerTournamentsScreen() {
  const { workspace } = useAuth();
  const tournamentsQuery = useAllTournaments();
  const mineQuery = useMyRegistrations();
  useRefetchStaleOnFocus(qk.tournaments);
  useRefetchStaleOnFocus(qk.myRegistrations());
  const open = (tournamentsQuery.data ?? []).filter((t) => t.is_public !== false);
  const mine = mineQuery.data ?? [];
  const loading = tournamentsQuery.isPending || mineQuery.isPending;
  // A failed fetch with nothing cached — shown as an error with Retry, never as "no tournaments".
  const failed = (tournamentsQuery.isError && !tournamentsQuery.data) || (mineQuery.isError && !mineQuery.data);
  const loadError = failed ? loadErrorMessage(tournamentsQuery.error ?? mineQuery.error) : null;
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const refresh = useCallback(
    () => Promise.all([tournamentsQuery.refetch(), mineQuery.refetch()]),
    [tournamentsQuery, mineQuery],
  );
  const load = refresh;

  async function register(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await client().registerForTournament(id, "player");
      // Registering changes who is in which tournament: refresh both lists.
      await queryClient.invalidateQueries({ queryKey: ["tournaments"] });
      router.push({ pathname: "/player/tournament-detail", params: { tournamentId: id } });
    } catch (e) {
      setError(errorText(e, "Registration failed"));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="scoreboard"
      statusBar="light"
      background="brand"
      onRefresh={refresh}
      footer={
        <BottomAction>
          <Button
            tone="outline"
            label="Back"
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/player"))}
          />
        </BottomAction>
      }
    >
      <View
        style={{
          backgroundColor: semantic.colors.brand,
          paddingHorizontal: spacing.xl,
          paddingTop: spacing.lg,
          paddingBottom: spacing.xl5,
        }}
      >
        <Text variant="caption" tone="textInverseMuted" style={{ fontWeight: "700" }}>
          EVENTS
        </Text>
        <Text variant="heading" style={{ color: semantic.colors.textInverse, marginTop: spacing.xs }}>
          Tournaments
        </Text>
        <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, marginTop: spacing.smd }}>
          {mine.length > 0
            ? `You're registered for ${mine.length} event${mine.length === 1 ? "" : "s"}`
            : "Register for an event to follow standings"}
        </Text>
      </View>

      <ScrollView
        style={{
          flex: 1,
          backgroundColor: semantic.colors.background,
          borderTopLeftRadius: 28,
          borderTopRightRadius: 28,
        }}
        contentContainerStyle={{
          paddingHorizontal: spacing.xl,
          paddingTop: spacing.xl5,
          paddingBottom: spacing.xl5,
          gap: spacing.lgx,
        }}
      >
        {error ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
            <TriangleAlert size={14} strokeWidth={2.4} color={semantic.colors.danger} />
            <Text variant="caption" tone="danger" style={{ flex: 1 }}>{error}</Text>
          </View>
        ) : null}

        {loading ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <ActivityIndicator size="small" color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading tournaments…</Text>
          </View>
        ) : loadError ? (
          <ErrorState title="Couldn't load tournaments" message={loadError} onRetry={() => void load()} />
        ) : open.length === 0 ? (
          <EmptyState
            icon={Trophy}
            title="No tournaments scheduled"
            hint="Club events will show here."
          />
        ) : (
          open.map((t) => {
            const reg = mine.find((m) => m.tournament_id === t.id);
            const canRegister = !reg && isRegistrationOpen(t.status);
            return (
              <View
                key={t.id}
                style={{
                  borderRadius: radius.xl,
                  borderWidth: 1,
                  borderColor: semantic.colors.borderLight,
                  backgroundColor: semantic.colors.surface,
                  padding: spacing.lgx,
                  gap: spacing.mdg,
                }}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                  <View
                    style={{
                      width: 44,
                      height: 44,
                      borderRadius: radius.md,
                      backgroundColor: semantic.colors.brandSoft,
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    <Trophy size={20} strokeWidth={2.2} color={semantic.colors.brand} />
                  </View>
                  <View style={{ flex: 1, gap: 2 }}>
                    <Text variant="body" style={{ fontWeight: "800", color: semantic.colors.text }} numberOfLines={2}>
                      {t.name}
                    </Text>
                    <Text variant="caption" tone="textMuted">
                      {dateRangeLabel(t.start_date ?? t.starts_at, t.end_date ?? t.ends_at) ?? ""}
                    </Text>
                  </View>
                  <Chip tone={statusTone(t.status)} label={tournamentStatusLabel(t.status)} />
                </View>

                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, flexWrap: "wrap" }}>
                  <Chip tone="muted" label={`${t.number_of_rounds ?? 1} round${(t.number_of_rounds ?? 1) === 1 ? "" : "s"}`} />
                  {(() => {
                    // Prefer the viewer's own rate; otherwise show member /
                    // non-member fees side by side when they differ.
                    const base = Number(t.entry_fee ?? 0);
                    const member = t.entry_fee_member != null ? Number(t.entry_fee_member) : base;
                    const nonMember = t.entry_fee_non_member != null ? Number(t.entry_fee_non_member) : base;
                    const naira = (n: number) => `₦${n.toLocaleString("en-NG")}`;
                    if (t.your_entry_fee != null) {
                      return t.your_entry_fee > 0 ? (
                        <Chip tone="muted" label={`${naira(t.your_entry_fee)} entry`} />
                      ) : (
                        <Chip tone="muted" label="Free entry" />
                      );
                    }
                    if (member !== nonMember) {
                      return <Chip tone="muted" label={`${member > 0 ? naira(member) : "Free"} members · ${nonMember > 0 ? naira(nonMember) : "Free"} others`} />;
                    }
                    return base > 0 ? (
                      <Chip tone="muted" label={`${naira(base)} entry`} />
                    ) : (
                      <Chip tone="muted" label="Free entry" />
                    );
                  })()}
                  {t.format ? <Chip tone="muted" label={tournamentFormatLabel(t.format)} /> : null}
                </View>

                {t.description ? (
                  <Text variant="caption" tone="textMuted" numberOfLines={3}>
                    {t.description}
                  </Text>
                ) : null}

                <View style={{ flexDirection: "row", gap: spacing.mdg }}>
                  {canRegister ? (
                    <Button
                      tone="brand"
                      label="Register"
                      loading={busyId === t.id}
                      style={{ flex: 1 }}
                      onPress={() => void register(t.id)}
                    />
                  ) : null}
                  <Button
                    tone="outline"
                    label={reg ? "View my entry" : "Standings"}
                    style={{ flex: 1 }}
                    onPress={() =>
                      router.push({
                        pathname: reg ? "/player/tournament-detail" : "/player/tournament-scoreboard",
                        params: { tournamentId: t.id, tournamentName: t.name },
                      })
                    }
                  />
                </View>
              </View>
            );
          })
        )}
      </ScrollView>
    </RoleScreen>
  );
}