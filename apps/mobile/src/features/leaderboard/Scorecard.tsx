import React from "react";
import { ScrollView, View } from "react-native";
import { Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { holeMark, toParColor, toParLabel, type HoleCell } from "./model";

const CELL = 28;

function Mark({ strokes, par }: { strokes: number | null; par: number | null }) {
  const mark = holeMark(strokes, par);
  const red = mark === "eagle" || mark === "birdie";
  const color = red ? semantic.colors.danger : semantic.colors.text;
  const round = mark === "eagle" || mark === "birdie";
  const boxed = mark === "bogey" || mark === "double";
  const double = mark === "eagle" || mark === "double";
  const label = strokes == null ? "" : String(strokes);
  const inner = (
    <View
      style={{
        width: double ? CELL - 8 : CELL - 4,
        height: double ? CELL - 8 : CELL - 4,
        borderRadius: round ? radius.full : 3,
        borderWidth: round || boxed ? 1.4 : 0,
        borderColor: color,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <Text font="display" style={{ fontSize: 12.5, fontWeight: "800", color: strokes == null ? semantic.colors.textMuted : color }}>
        {label}
      </Text>
    </View>
  );
  return (
    <View style={{ width: CELL, height: CELL, alignItems: "center", justifyContent: "center" }}>
      {double ? (
        <View style={{ width: CELL - 2, height: CELL - 2, borderRadius: round ? radius.full : 4, borderWidth: 1.4, borderColor: color, alignItems: "center", justifyContent: "center" }}>
          {inner}
        </View>
      ) : (
        inner
      )}
    </View>
  );
}

function NineRow({ label, holes, showPoints }: { label: string; holes: HoleCell[]; showPoints?: boolean }) {
  const points = holes.reduce((t, h) => t + (h.points ?? 0), 0);
  if (holes.length === 0) return null;
  const strokes = holes.reduce((t, h) => t + (h.strokes ?? 0), 0);
  const parSum = holes.reduce((t, h) => t + (h.par ?? 0), 0);
  const playedPar = holes.reduce((t, h) => t + (h.strokes != null && h.par != null ? h.par : 0), 0);
  const any = holes.some((h) => h.strokes != null);
  const cell = { width: CELL, alignItems: "center" as const };
  return (
    <View style={{ gap: 2 }}>
      <View style={{ flexDirection: "row", alignItems: "center" }}>
        <Text variant="caption" tone="textMuted" style={{ width: 38, fontWeight: "800" }}>{label}</Text>
        {holes.map((h) => (
          <View key={h.hole_number} style={cell}>
            <Text variant="caption" tone="textMuted" style={{ fontSize: 10, fontWeight: "800" }}>{h.hole_number}</Text>
          </View>
        ))}
        <Text variant="caption" tone="textMuted" style={{ width: 34, textAlign: "right", fontWeight: "800" }}>Tot</Text>
      </View>
      <View style={{ flexDirection: "row", alignItems: "center" }}>
        <Text variant="caption" tone="textMuted" style={{ width: 38 }}>Par</Text>
        {holes.map((h) => (
          <View key={h.hole_number} style={cell}>
            <Text variant="caption" tone="textMuted" style={{ fontSize: 11 }}>{h.par ?? "–"}</Text>
          </View>
        ))}
        <Text variant="caption" tone="textMuted" style={{ width: 34, textAlign: "right" }}>{parSum || "–"}</Text>
      </View>
      <View style={{ flexDirection: "row", alignItems: "center" }}>
        <Text variant="caption" style={{ width: 38, fontWeight: "800", color: semantic.colors.text }}>Score</Text>
        {holes.map((h) => (
          <Mark key={h.hole_number} strokes={h.strokes} par={h.par} />
        ))}
        <Text
          font="display"
          style={{ width: 34, textAlign: "right", fontSize: 13, fontWeight: "800", color: any ? toParColor(strokes - playedPar) : semantic.colors.textMuted }}
        >
          {any ? strokes : "–"}
        </Text>
      </View>
      {showPoints ? (
        <View style={{ flexDirection: "row", alignItems: "center" }}>
          <Text variant="caption" style={{ width: 38, fontWeight: "800", color: semantic.colors.brand }}>Pts</Text>
          {holes.map((h) => (
            <View key={h.hole_number} style={cell}>
              <Text variant="caption" style={{ fontSize: 11, fontWeight: "700", color: h.points == null ? semantic.colors.textMuted : semantic.colors.brand }}>
                {h.strokes == null ? "" : (h.points ?? "–")}
              </Text>
            </View>
          ))}
          <Text font="display" style={{ width: 34, textAlign: "right", fontSize: 13, fontWeight: "800", color: any ? semantic.colors.brand : semantic.colors.textMuted }}>
            {any ? points : "–"}
          </Text>
        </View>
      ) : null}
    </View>
  );
}

/** Classic hole-by-hole card: front and back nine with a par row; birdies
 *  circled, bogeys boxed (see model.ts for the convention). */
export function Scorecard({ holes, showPoints = false }: { holes: HoleCell[]; showPoints?: boolean }) {
  const front = holes.filter((h) => h.hole_number <= 9);
  const back = holes.filter((h) => h.hole_number > 9);
  const played = holes.filter((h) => h.strokes != null);
  const toPar = played.reduce((t, h) => t + ((h.strokes ?? 0) - (h.par ?? h.strokes ?? 0)), 0);
  return (
    <View
      style={{
        marginHorizontal: spacing.lgx,
        marginBottom: spacing.lgx,
        borderRadius: radius.xl,
        backgroundColor: semantic.colors.surfaceMuted,
        padding: spacing.lg,
        gap: spacing.lg,
      }}
      accessibilityLabel={`Scorecard, ${played.length} holes played, ${toParLabel(played.length ? toPar : null)}`}
    >
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.lg, flexDirection: "column" }}>
        <NineRow label="Out" holes={front} showPoints={showPoints} />
        <NineRow label="In" holes={back} showPoints={showPoints} />
      </ScrollView>
      <View style={{ flexDirection: "row", gap: spacing.lg, flexWrap: "wrap" }}>
        {[
          { k: "Eagle", round: true, double: true },
          { k: "Birdie", round: true },
          { k: "Bogey", box: true },
          { k: "Double+", box: true, double: true },
        ].map((l) => (
          <View key={l.k} style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
            <View
              style={{
                width: 10,
                height: 10,
                borderRadius: l.round ? 5 : 2,
                borderWidth: l.double ? 2.4 : 1.2,
                borderColor: l.round ? semantic.colors.danger : semantic.colors.text,
              }}
            />
            <Text variant="caption" tone="textMuted" style={{ fontSize: 10 }}>{l.k}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}
