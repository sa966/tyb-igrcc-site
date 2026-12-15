import React from "react";
import { Image, Platform, Share, View } from "react-native";
import { Share2 } from "lucide-react-native";
import { Text, PressableScale as Pressable } from "@tyb/ui-native";
import type { RoundScorecard, ScorecardParticipant } from "@tyb/schema";
import { roundHoleNumbers } from "../../lib/labels";
import { shareLinks } from "../../lib/app-links";

const GREEN = "#1F8F45";
const RED = "#E5202E";
const BLUE = "#3D8BE0";
const NAVY = "#1F4E8C";
const STRIPE = "#F4F5F4";
const INK = "#1D1D1F";
const MUTED = "#8A8F8C";

export const COURSE_NAME = "TYB International Golf Resort";

/** "2026-10-15…" → "10/15/2026" (as on the club's printed card). */
export function cardDate(iso?: string | null): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[2]}/${m[3]}/${m[1]}` : "";
}

/** Every hole the round plays, plus any scored outside it, in order. */
export function scorecardHoleNumbers(card: RoundScorecard): number[] {
  const set = new Set(roundHoleNumbers(card.hole_type, card.holes.length || null));
  for (const p of card.participants) for (const s of p.scores) set.add(s.hole_number);
  return [...set].sort((a, b) => a - b);
}

/** The API sometimes sends only first/last name (no `name`). */
export function playerName(p: ScorecardParticipant): string {
  return p.name?.trim() || [p.first_name, p.last_name].filter(Boolean).join(" ") || p.username || "Player";
}

/** Opens the share sheet with one player's card as text plus a link. */
export async function shareScorecard(card: RoundScorecard, player: ScorecardParticipant, roundId?: string) {
  const url = roundId ? shareLinks.playerCard(roundId, player.account_id) : undefined;
  const stableford = card.scoring_format === "stableford";
  const title = `${playerName(player)} · Game ${cardDate(card.date)}`;
  const score = stableford ? `${player.stableford_total ?? 0} pts (${player.gross} gross)` : `${player.gross} gross / ${player.net} net`;
  const message = `${title}\n${COURSE_NAME}\nScore ${score} · CR ${card.course_rating ?? "–"} · Slope ${card.slope_rating ?? "–"}`;
  try {
    // iOS shows `url` as a rich link; Android ignores it, so it goes in the text there.
    await Share.share(
      url ? (Platform.OS === "ios" ? { title, message, url } : { title, message: `${message}\n\n${url}` }) : { title, message },
    );
  } catch {
    // Share sheet dismissed / unavailable — nothing to do.
  }
}

/** Golf convention: a plus handicap (stored negative) reads "+0.7"; others plain. */
const golfHcp = (n: number, digits = 0) => (n < 0 ? `+${Math.abs(n).toFixed(digits)}` : n.toFixed(digits));

/** Birdie or better → red circle (eagle gets a ring), bogey → blue square,
 *  double bogey or worse → navy square, par → plain. */
function ScoreMark({ strokes, par }: { strokes: number; par?: number }) {
  const diff = par != null ? strokes - par : 0;
  const base = { width: 24, height: 24, alignItems: "center" as const, justifyContent: "center" as const };
  const text = (color: string) => (
    <Text style={{ fontSize: 14, fontWeight: "800", color }}>{strokes}</Text>
  );
  if (par == null || diff === 0) return <View style={base}>{text(INK)}</View>;
  if (diff < 0) {
    const dot = <View style={{ ...base, borderRadius: 12, backgroundColor: RED }}>{text("#fff")}</View>;
    return diff <= -2 ? (
      <View style={{ width: 28, height: 28, borderRadius: 14, borderWidth: 1.5, borderColor: RED, alignItems: "center", justifyContent: "center" }}>{dot}</View>
    ) : (
      dot
    );
  }
  return <View style={{ ...base, borderRadius: 3, backgroundColor: diff === 1 ? BLUE : NAVY }}>{text("#fff")}</View>;
}

function Cell({ children, width }: { children: React.ReactNode; width?: number }) {
  return <View style={{ flex: width ? undefined : 1, width, alignItems: "center", justifyContent: "center" }}>{children}</View>;
}

function Nine({
  card,
  player,
  holes,
  totalLabel,
  stableford,
}: {
  card: RoundScorecard;
  player: ScorecardParticipant;
  holes: number[];
  totalLabel: string;
  stableford: boolean;
}) {
  const info = new Map(card.holes.map((h) => [h.hole_number, h]));
  const score = new Map(player.scores.map((s) => [s.hole_number, s]));
  const sum = (f: (n: number) => number | undefined) => {
    const vals = holes.map(f).filter((v): v is number => v != null);
    return vals.length ? vals.reduce((a, b) => a + b, 0) : null;
  };
  const LABEL_W = 48;
  const TOTAL_W = 32;
  const row = (label: string, cells: (n: number) => React.ReactNode, total: React.ReactNode, opts: { bold?: boolean; stripe?: boolean } = {}) => (
    <View style={{ flexDirection: "row", alignItems: "center", minHeight: 38, borderRadius: 12, backgroundColor: opts.stripe ? STRIPE : "transparent", paddingHorizontal: 6 }}>
      <View style={{ width: LABEL_W }}>
        <Text style={{ fontSize: 15, fontWeight: opts.bold ? "800" : "500", color: opts.bold ? INK : MUTED }}>{label}</Text>
      </View>
      {holes.map((n) => <Cell key={n}>{cells(n)}</Cell>)}
      <Cell width={TOTAL_W}>{total}</Cell>
    </View>
  );
  const plain = (v: number | null | undefined, color = MUTED, bold = false) => (
    <Text style={{ fontSize: 15, fontWeight: bold ? "800" : "500", color }}>{v ?? ""}</Text>
  );

  const par = sum((n) => info.get(n)?.par);
  const gross = sum((n) => score.get(n)?.strokes);
  const net = sum((n) => score.get(n)?.net);
  const pts = sum((n) => score.get(n)?.stableford_points ?? undefined);

  return (
    <View style={{ gap: 2 }}>
      <View style={{ flexDirection: "row", alignItems: "center", height: 40, borderRadius: 20, backgroundColor: GREEN, paddingHorizontal: 6 }}>
        <View style={{ width: LABEL_W, paddingLeft: 6 }}>
          <Text style={{ fontSize: 15, fontWeight: "800", color: "#fff" }}>Hole</Text>
        </View>
        {holes.map((n) => (
          <Cell key={n}>
            <Text style={{ fontSize: 15, fontWeight: "800", color: "#fff" }}>{n}</Text>
          </Cell>
        ))}
        <Cell width={TOTAL_W}>
          <Text style={{ fontSize: 13, fontWeight: "800", color: "#fff" }}>{totalLabel}</Text>
        </Cell>
      </View>
      {row("HCP", (n) => plain(info.get(n)?.stroke_index), null)}
      {row("Par", (n) => plain(info.get(n)?.par, INK), plain(par, INK), { stripe: true })}
      {row(
        "Score",
        (n) => {
          const s = score.get(n);
          return s ? <ScoreMark strokes={s.strokes} par={info.get(n)?.par ?? s.par} /> : plain(null);
        },
        plain(gross, INK, true),
        { bold: true },
      )}
      {row("Net", (n) => plain(score.get(n)?.net), plain(net), { stripe: true })}
      {stableford ? row("Pts", (n) => plain(score.get(n)?.stableford_points ?? null, GREEN, true), plain(pts, GREEN, true)) : null}
    </View>
  );
}

/** One player's scorecard, laid out like the club's printed card. */
export function ScorecardCard({ card, player, holeNumbers, onShare }: { card: RoundScorecard; player: ScorecardParticipant; holeNumbers: number[]; onShare?: () => void }) {
  const stableford = card.scoring_format === "stableford";
  const avatar = player.profile_image_url || player.avatar_url;
  const front = holeNumbers.filter((n) => n <= 9);
  const back = holeNumbers.filter((n) => n >= 10);
  const name = playerName(player);
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
  const hcp = player.handicap != null ? `HCP ${golfHcp(Number(player.handicap), 1)}` : null;
  const phcp = player.playing_hcp != null ? `PHCP ${golfHcp(Number(player.playing_hcp))}` : null;
  const date = cardDate(card.date);

  return (
    <View style={{ backgroundColor: "#fff", borderRadius: 20, paddingVertical: 20, paddingHorizontal: 8, gap: 20 }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 16, paddingHorizontal: 6 }}>
        {avatar ? (
          <Image source={{ uri: avatar }} style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: STRIPE }} />
        ) : (
          <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: GREEN, alignItems: "center", justifyContent: "center" }}>
            <Text style={{ color: "#fff", fontSize: 22, fontWeight: "800" }}>{initials}</Text>
          </View>
        )}
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={{ fontSize: 20, fontWeight: "700", color: "#173B26" }} numberOfLines={2}>{name}</Text>
          {hcp ? <Text style={{ fontSize: 15, color: "#173B26" }}>{phcp ? `${hcp} (${phcp})` : hcp}</Text> : null}
        </View>
      </View>

      <View style={{ paddingHorizontal: 6, gap: 2 }}>
        <Text style={{ fontSize: 18, fontWeight: "700", color: INK }}>Game {date}</Text>
        <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
          <Text style={{ fontSize: 14, color: "#444", flexShrink: 1 }} numberOfLines={1}>{COURSE_NAME}</Text>
          <Text style={{ fontSize: 14, color: "#444" }}>{date}</Text>
        </View>
        {player.tee_box_name ? <Text style={{ fontSize: 14, color: "#444", alignSelf: "flex-end" }}>{player.tee_box_name}</Text> : null}
      </View>

      {front.length ? <Nine card={card} player={player} holes={front} totalLabel="Out" stableford={stableford} /> : null}
      {back.length ? <Nine card={card} player={player} holes={back} totalLabel="In" stableford={stableford} /> : null}

      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", paddingHorizontal: 6 }}>
        <Text style={{ fontSize: 17, color: "#444" }}>
          CR <Text style={{ fontSize: 19, fontWeight: "800", color: INK }}>{card.course_rating != null ? Number(card.course_rating).toFixed(1) : "–"}</Text>
        </Text>
        <Text style={{ fontSize: 17, color: "#444" }}>
          Score <Text style={{ fontSize: 19, fontWeight: "800", color: INK }}>{stableford ? `${player.stableford_total ?? 0} pts` : `${player.gross}/${player.net}`}</Text>
        </Text>
        <Text style={{ fontSize: 17, color: "#444" }}>
          Slope <Text style={{ fontSize: 19, fontWeight: "800", color: INK }}>{card.slope_rating ?? "–"}</Text>
        </Text>
      </View>

      {onShare ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Share ${name}'s scorecard`}
          onPress={onShare}
          style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, minHeight: 46, borderRadius: 23, borderWidth: 1.5, borderColor: GREEN, backgroundColor: pressed ? "#E8F4EC" : "#fff", marginHorizontal: 6 })}
        >
          <Share2 size={17} strokeWidth={2.4} color={GREEN} />
          <Text style={{ fontSize: 16, fontWeight: "800", color: GREEN }}>Share scorecard</Text>
        </Pressable>
      ) : null}
    </View>
  );
}
