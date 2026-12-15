import React, { useCallback, useEffect, useState } from "react";
import { View } from "react-native";
import { HandicapBadge, Text, FillBar } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { AccountStatistics } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { client } from "../../lib/client";
import { gradeFor } from "../../lib/grade-for";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export default function StatsScreen() {
  const { profile, workspace } = useAuth();
  const [stats, setStats] = useState<AccountStatistics | null>(null);
  const [error, setError] = useState(false);

  const load = useCallback(
    () =>
      client()
        .getAccountStatistics()
        .then((s) => {
          setStats(s);
          setError(false);
        })
        .catch(() => setError(true)),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);
  useAutoRefresh(load);

  const index = profile?.handicap;
  const played = stats?.total_rounds ?? 0;
  const birdies = stats?.total_birdies ?? 0;
  const pars = stats?.total_pars ?? 0;
  const bogeys = stats?.total_bogeys ?? 0;
  const worse = (stats?.total_double_bogeys ?? 0) + (stats?.total_triple_bogeys ?? 0);
  const totalCount = birdies + pars + bogeys + worse || 1;

  const breakdown = [
    { label: "Birdies or better", value: birdies, pct: Math.round((birdies / totalCount) * 100) },
    { label: "Pars", value: pars, pct: Math.round((pars / totalCount) * 100) },
    { label: "Bogeys", value: bogeys, pct: Math.round((bogeys / totalCount) * 100) },
    { label: "Double or worse", value: worse, pct: Math.round((worse / totalCount) * 100) },
  ];

  const tiles = [
    { label: "Rounds played", value: String(played), detail: played === 1 ? "Round" : "Rounds" },
    { label: "Avg score (18)", value: stats && stats.average_score > 0 ? stats.average_score.toFixed(1) : "—", detail: "Career" },
    { label: "Best round", value: stats && stats.best_score > 0 ? String(stats.best_score) : "—", detail: "Gross" },
    { label: "Worst round", value: stats && stats.worst_score > 0 ? String(stats.worst_score) : "—", detail: "Gross" },
  ];

  return (
    <RoleScreen workspace={workspace} activeTab="profile" onRefresh={load}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl5 }}>
        <Text variant="display" style={{ fontSize: 24, color: semantic.colors.text }}>Your game</Text>
        <Text variant="body" tone="textMuted" style={{ marginTop: 2 }}>
          {error ? "Couldn't load statistics right now." : played > 0 ? `${played} round${played === 1 ? "" : "s"} on record` : "No rounds recorded yet"}
        </Text>

        <View style={{ marginTop: spacing.lgx, borderRadius: 24, backgroundColor: semantic.colors.brand, padding: spacing.xl }}>
          <View style={{ flexDirection: "row", alignItems: "flex-start", justifyContent: "space-between" }}>
            <View>
              <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, textTransform: "uppercase", letterSpacing: 1, fontWeight: "700" }}>Handicap index</Text>
              {/* Only the handicap index is shown: a playing (course) handicap
                  depends on the tee's course/slope rating, which the profile
                  doesn't carry, so it isn't approximated here. */}
              <View style={{ flexDirection: "row", alignItems: "flex-end", gap: spacing.mdg, marginTop: spacing.smd }}>
                <Text font="display" style={{ color: semantic.colors.textInverse, fontSize: 42, lineHeight: 42, fontWeight: "800" }}>
                  {index != null ? index.toFixed(1) : "—"}
                </Text>
              </View>
            </View>
            {index != null ? (
              <HandicapBadge grade={gradeFor(index)} index={index} />
            ) : null}
          </View>
        </View>

        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.mdg, marginTop: spacing.lgx }}>
          {tiles.map((t) => (
            <View key={t.label} style={{ flexBasis: "47%", flexGrow: 1, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
              <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 0.8, fontWeight: "700" }}>{t.label}</Text>
              <Text font="display" style={{ fontSize: 22, fontWeight: "800", color: semantic.colors.text, marginTop: 4 }}>{t.value}</Text>
              <Text variant="caption" tone="textMuted" style={{ marginTop: 4 }}>{t.detail}</Text>
            </View>
          ))}
        </View>

        <View style={{ marginTop: spacing.xl5 }}>
          <Text variant="label" style={{ color: semantic.colors.text }}>Scoring breakdown</Text>
          <View style={{ marginTop: spacing.mdg, gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
            {played === 0 ? (
              <Text variant="caption" tone="textMuted">Play your first round to see your breakdown.</Text>
            ) : (
              breakdown.map((row) => (
                <View key={row.label}>
                  <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" }}>
                    <Text variant="caption" style={{ fontWeight: "600", color: semantic.colors.text }}>{row.label}</Text>
                    <Text variant="caption" style={{ fontWeight: "700", color: semantic.colors.textMuted }}>{row.value} · {row.pct}%</Text>
                  </View>
                  <View style={{ marginTop: 4 }}>
                    <FillBar filled={row.pct} capacity={100} height={8} showLabel={false} />
                  </View>
                </View>
              ))
            )}
          </View>
        </View>
      </View>
    </RoleScreen>
  );
}
