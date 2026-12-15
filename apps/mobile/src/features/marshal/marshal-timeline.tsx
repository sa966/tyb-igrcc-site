import React from "react";
import { View } from "react-native";
import { Text } from "@tyb/ui-native";
import { fontSize, fontWeights, radius, semantic, spacing } from "@tyb/tokens";
import type { MarshalRosterEntry } from "@tyb/schema";

const DOT = 14;
const LINE = 2;

/** "Hole 4", "Holes 1–3", "Holes 1–3, 7" from a sorted list of hole numbers. */
export function holesLabel(holes: number[]): string {
  if (holes.length === 0) return "";
  const runs: string[] = [];
  let start = holes[0];
  let prev = holes[0];
  for (let i = 1; i <= holes.length; i++) {
    const h = holes[i];
    if (h === prev + 1) {
      prev = h;
      continue;
    }
    runs.push(start === prev ? `${start}` : `${start}–${prev}`);
    start = h;
    prev = h;
  }
  return `${holes.length === 1 ? "Hole" : "Holes"} ${runs.join(", ")}`;
}

/**
 * Who covers which holes, as a vertical timeline: one node per marshal in hole
 * order, joined by a line. The signed-in marshal is highlighted so they can
 * find themselves at a glance.
 */
export function MarshalTimeline({ roster, myAccountId }: { roster: MarshalRosterEntry[]; myAccountId?: string | null }) {
  if (roster.length === 0) return null;
  return (
    <View style={{ gap: spacing.xs }} accessibilityLabel="Marshal assignments">
      <Text variant="eyebrow" font="display" tone="textMuted" style={{ textTransform: "uppercase" }}>
        Marshals · {roster.length}
      </Text>
      <View>
        {roster.map((m, i) => {
          const mine = myAccountId != null && m.account_id === myAccountId;
          const last = i === roster.length - 1;
          const coverage = m.all_holes ? "All holes" : holesLabel(m.holes);
          return (
            <View
              key={m.account_id}
              style={{ flexDirection: "row", gap: spacing.mdg }}
              accessible
              accessibilityLabel={`${m.name}${mine ? ", you" : ""}, ${coverage}`}
            >
              <View style={{ width: DOT, alignItems: "center" }}>
                <View
                  style={{
                    width: DOT,
                    height: DOT,
                    marginTop: spacing.xs,
                    borderRadius: radius.full,
                    backgroundColor: mine ? semantic.colors.accent : semantic.colors.brand,
                    borderWidth: 2,
                    borderColor: mine ? semantic.colors.brand : semantic.colors.brandSoft,
                  }}
                />
                {!last ? <View style={{ flex: 1, width: LINE, backgroundColor: semantic.colors.borderLight }} /> : null}
              </View>
              <View style={{ flex: 1, paddingBottom: last ? 0 : spacing.lg, gap: 2 }}>
                <Text variant="body" numberOfLines={1} style={{ fontWeight: mine ? fontWeights.bold : fontWeights.medium, color: semantic.colors.text }}>
                  {m.name}
                  {mine ? "  (you)" : ""}
                </Text>
                <Text variant="caption" tone="textMuted" style={{ fontSize: fontSize.sm }}>
                  {coverage}
                  {m.role === "official" ? " · Official" : ""}
                </Text>
              </View>
            </View>
          );
        })}
      </View>
    </View>
  );
}
