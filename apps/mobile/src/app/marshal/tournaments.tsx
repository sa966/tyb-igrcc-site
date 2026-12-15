import React, { useCallback } from "react";
import { ActivityIndicator, View } from "react-native";
import { router } from "expo-router";
import { MapPin, ShieldCheck, Trophy } from "lucide-react-native";
import { Button, Chip, EmptyState, ListRow, ScreenHero, Text } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import type { MyTournamentRegistration } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { Entrance } from "../../features/marshal/motion";
import { MarshalTimeline } from "../../features/marshal/marshal-timeline";
import { dateRangeLabel, registrationStatusLabel } from "../../lib/labels";
import { errorText } from "../../lib/errors";
import { qk, useMyRegistrations, useRefetchStaleOnFocus } from "../../lib/queries";

const SCORER_ROLES = ["marshal", "official"];

function scopeLabel(reg: MyTournamentRegistration): string {
  const scopes = reg.scopes ?? [];
  if (scopes.length === 0) return "No assignments yet";
  const byType = { tournament: 0, team: 0, player: 0 } as Record<string, number>;
  for (const s of scopes) {
    const t = s.scope_type ?? "tournament";
    byType[t] = (byType[t] ?? 0) + 1;
  }
  const parts: string[] = [];
  if (byType.tournament > 0) parts.push("Whole field");
  if (byType.team > 0) parts.push(`${byType.team} team${byType.team === 1 ? "" : "s"}`);
  if (byType.player > 0) parts.push(`${byType.player} player${byType.player === 1 ? "" : "s"}`);
  return parts.join(" · ");
}

function statusTone(status: string): "online" | "muted" | "brand" {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "confirmed") return "online";
  if (s === "completed" || s === "cancelled") return "muted";
  return "brand";
}

/**
 * Marshal tournament hub — every tournament the signed-in marshal/official is
 * registered for, with the scoring assignments the backend has approved for
 * them. Tapping through opens the round picker for that tournament.
 */
export default function MarshalTournamentsScreen() {
  const { workspace, profile } = useAuth();
  const query = useMyRegistrations(SCORER_ROLES);
  useRefetchStaleOnFocus(qk.myRegistrations(SCORER_ROLES));
  const rows = query.data ?? [];
  // Cached rows stay on screen through refreshes and failures; only a first
  // load with nothing cached shows the spinner or an error.
  const loading = query.isPending;
  const error = query.isError && !query.data ? errorText(query.error, "Failed to load tournaments") : null;
  const refresh = useCallback(() => query.refetch(), [query]);

  const scorables = rows.filter((r) => r.registration_status === "confirmed");

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="tournaments"
      statusBar="light"
      background="brand"
      onRefresh={refresh}
      footer={
        <View style={{ paddingHorizontal: spacing.xl, gap: spacing.mdg }}>
          <Button tone="outline" icon={Trophy} label="Back to rounds" onPress={() => router.replace("/marshal")} />
        </View>
      }
    >
      <ScreenHero
        fill={false}
        eyebrow="Marshal"
        title="Tournaments"
        subtitle={
          scorables.length > 0
            ? `${scorables.length} event${scorables.length === 1 ? "" : "s"} you can score`
            : "No scoring assignments yet"
        }
      >
        {error ? <Text variant="caption" tone="danger">{error}</Text> : null}

        {loading ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <ActivityIndicator size="small" color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading tournaments…</Text>
          </View>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={Trophy}
            iconTone="muted"
            title="You have not been registered as a marshal or official on any tournament yet."
          />
        ) : (
          rows.map((r, i) => {
            const confirmed = r.registration_status === "confirmed";
            return (
              <Entrance key={r.tournament_id} index={i}>
                <ListRow
                  icon={Trophy}
                  iconTone={confirmed ? "brand" : "muted"}
                  title={r.tournament_name ?? "Tournament"}
                  titleLines={2}
                  meta={dateRangeLabel(r.start_date, r.end_date) ?? "—"}
                  disabled={!confirmed}
                  chevron={confirmed}
                  accessibilityLabel={`${r.tournament_name ?? "Tournament"}, ${scopeLabel(r)}`}
                  onPress={() =>
                    router.push({
                      pathname: "/marshal/tournament-rounds",
                      params: { tournamentId: r.tournament_id, tournamentName: r.tournament_name ?? "Tournament" },
                    })
                  }
                >
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm, flexWrap: "wrap" }}>
                    <Chip tone={statusTone(r.registration_status)} label={registrationStatusLabel(r.registration_status ?? "pending")} />
                    <Chip tone="muted" label={registrationStatusLabel(r.registration_role)} />
                  </View>

                  <Text variant="caption" tone="textMuted">{scopeLabel(r)}</Text>

                  {r.course_name ?? r.venue_name ? (
                    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                      <MapPin size={13} strokeWidth={2.4} color={semantic.colors.brand} />
                      <Text variant="caption" tone="textMuted" style={{ flex: 1 }} numberOfLines={2}>
                        {r.course_name ?? r.venue_name}
                      </Text>
                    </View>
                  ) : null}

                  {(r.marshal_roster ?? []).length > 0 ? (
                    <MarshalTimeline roster={r.marshal_roster ?? []} myAccountId={profile?.id} />
                  ) : (r.marshal_names ?? []).length > 0 ? (
                    <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.mdg }}>
                      <ShieldCheck size={13} strokeWidth={2.4} color={semantic.colors.brand} />
                      <Text variant="caption" tone="textMuted" style={{ flex: 1 }}>
                        {(r.marshal_names ?? []).length === 1 ? "Marshal: " : "Marshals: "}
                        {(r.marshal_names ?? []).join(", ")}
                      </Text>
                    </View>
                  ) : null}
                </ListRow>
              </Entrance>
            );
          })
        )}
      </ScreenHero>
    </RoleScreen>
  );
}
