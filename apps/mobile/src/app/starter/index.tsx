import React, { useMemo, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ChevronLeft, ChevronRight, Clock3, QrCode, UserPlus } from "lucide-react-native";
import { Button, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import {
  formatTeeTime,
  checkInOpensAt,
  starterStatus,
  useCheckInRules,
  useStarterSheet,
} from "../../features/starter/home-data";
import { RoleScreen } from "../../components/role-screen";
import { WorkspaceSwitchButton } from "../../components/workspace-switch-button";
import { BookingRow } from "../../features/starter/BookingRow";
import { ErrorState } from "../../components/load-state";
import { dateLabel, todayISO } from "../../features/player/home-data";

function dayShift(base: Date, offset: number): { iso: string; label: string; sub: string } {
  const d = new Date(base);
  d.setDate(d.getDate() + offset);
  const iso = todayISO(d);
  const label = offset === 0 ? "Today" : offset === 1 ? "Tomorrow" : offset === -1 ? "Yesterday" : d.toLocaleDateString("en-GB", { weekday: "short" });
  return { iso, label, sub: String(d.getDate()).padStart(2, "0") };
}

export default function StarterTeeSheetScreen() {
  const { workspace } = useAuth();
  const rules = useCheckInRules();
  const [base] = useState(() => new Date());
  const [offset, setOffset] = useState(0);
  const date = dayShift(base, offset);
  const { loading, rows, error, refresh } = useStarterSheet(date.iso);

  const groups = useMemo(() => {
    const map = new Map<string, typeof rows>();
    for (const row of rows) {
      const key = formatTeeTime(row.tee_time);
      const list = map.get(key) ?? [];
      list.push(row);
      map.set(key, list);
    }
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [rows]);

  const totalPlayers = rows.reduce((sum, r) => sum + r.players_count, 0);

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="tees"
      statusBar="light"
      background="brand"
      onRefresh={refresh}
      banner={
        <View style={{ backgroundColor: semantic.colors.brand, paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xl }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <Text style={{ color: semantic.colors.textInverse, fontSize: 22, fontWeight: "800" }}>Tee sheet</Text>
            <WorkspaceSwitchButton workspace={workspace} />
          </View>

          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, marginTop: spacing.xl }}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Previous day"
              onPress={() => setOffset((o) => o - 1)}
              hitSlop={6}
              style={{ width: 44, height: 44, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.16)", alignItems: "center", justifyContent: "center" }}
            >
              <ChevronLeft size={20} strokeWidth={2.6} color={semantic.colors.textInverse} />
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={offset === 0 ? `Today, ${dateLabel(date.iso)}` : `${date.label}, ${dateLabel(date.iso)}. Tap to go back to today`}
              onPress={() => setOffset(0)}
              style={{ flex: 1, alignItems: "center" }}
            >
              <Text style={{ color: semantic.colors.textInverse, fontSize: 24, fontWeight: "800" }}>{date.label}</Text>
              <Text style={{ color: "rgba(255,255,255,0.8)", fontSize: 14, marginTop: 2 }}>{dateLabel(date.iso)}</Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Next day"
              onPress={() => setOffset((o) => o + 1)}
              hitSlop={6}
              style={{ width: 44, height: 44, borderRadius: radius.full, backgroundColor: "rgba(255,255,255,0.16)", alignItems: "center", justifyContent: "center" }}
            >
              <ChevronRight size={20} strokeWidth={2.6} color={semantic.colors.textInverse} />
            </Pressable>
          </View>

          <Text style={{ color: "rgba(255,255,255,0.85)", fontSize: 14, textAlign: "center", marginTop: spacing.lg }}>
            {rows.length} {rows.length === 1 ? "booking" : "bookings"} · {totalPlayers} {totalPlayers === 1 ? "golfer" : "golfers"}
            {offset !== 0 ? "  ·  Tap the date for today" : ""}
          </Text>
        </View>
      }
    >
      <View style={{ flex: 1, backgroundColor: semantic.colors.background, borderTopLeftRadius: 28, borderTopRightRadius: 28, paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl }}>
        {loading ? (
          <Text variant="body" tone="textMuted">Loading tee sheet…</Text>
        ) : error && groups.length === 0 ? (
          <ErrorState title="Couldn't load the tee sheet" message={error} onRetry={() => void refresh()} />
        ) : groups.length === 0 ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <Clock3 size={24} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text style={{ fontSize: 17, fontWeight: "700", color: semantic.colors.text }}>No bookings yet</Text>
            <Text variant="body" tone="textMuted" style={{ textAlign: "center" }}>
              Bookings and walk-ins for this day show up here.
            </Text>
            <Button tone="outline" size="md" label="Refresh" onPress={() => void refresh()} />
          </View>
        ) : (
          groups.map(([time, list]) => (
            <View key={time} style={{ gap: spacing.smd }}>
              <View style={{ flexDirection: "row", alignItems: "baseline", gap: spacing.mdg }}>
                <Text style={{ fontSize: 20, fontWeight: "800", color: semantic.colors.text }}>{time}</Text>
                <Text style={{ fontSize: 14, color: semantic.colors.textMuted }}>
                  {list.reduce((n, b) => n + b.players_count, 0)} golfers · {list.length} {list.length === 1 ? "booking" : "bookings"}
                </Text>
              </View>
              {list.map((b) => {
                const status = starterStatus(b, rules);
                return (
                  <BookingRow
                    key={b.id}
                    booking={b}
                    status={status}
                    opensAt={status === "upcoming" ? checkInOpensAt(b, rules) : null}
                    onPress={() => router.push(`/starter/check-in?booking=${b.id}`)}
                  />
                );
              })}
            </View>
          ))
        )}

        <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.xl }}>
          <View style={{ flex: 1 }}>
            <Button
              tone="outline"
              icon={QrCode}
              label="Check-in"
              onPress={() => router.push("/starter/scan")}
            />
          </View>
          <View style={{ flex: 1 }}>
            <Button
              tone="accent"
              icon={UserPlus}
              label="Walk-in"
              onPress={() => router.push("/starter/walk-ins")}
            />
          </View>
        </View>
      </View>
    </RoleScreen>
  );
}
