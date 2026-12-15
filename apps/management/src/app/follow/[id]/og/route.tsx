import { ImageResponse } from "next/og";

import { COURSE_NAME, cardDate, cardHoles, fetchPlayerCard, hcpLine, scoreLine } from "@/lib/scorecard";

/** Link-preview image (og:image) for a shared scorecard: the player, their
 *  score, and both nines with birdie/bogey marks. */
export const dynamic = "force-dynamic";

const GREEN = "#1F8F45";

function cell(strokes: number | undefined, par: number | undefined) {
  const base = { width: 40, height: 40, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22, fontWeight: 800 } as const;
  if (strokes == null) return <div style={{ ...base, color: "#C9CCCA" }}>–</div>;
  const diff = par != null ? strokes - par : 0;
  if (par == null || diff === 0) return <div style={{ ...base, color: "#1D1D1F" }}>{strokes}</div>;
  if (diff < 0) return <div style={{ ...base, borderRadius: 20, background: "#E5202E", color: "#fff" }}>{strokes}</div>;
  return <div style={{ ...base, borderRadius: 4, background: diff === 1 ? "#3D8BE0" : "#1F4E8C", color: "#fff" }}>{strokes}</div>;
}

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const player = new URL(request.url).searchParams.get("player");
  const card = await fetchPlayerCard(id, player);

  if (!card) {
    return new ImageResponse(
      (
        <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", background: GREEN, color: "#fff", fontSize: 64, fontWeight: 800 }}>
          {COURSE_NAME}
        </div>
      ),
      { width: 1200, height: 630 },
    );
  }

  const info = new Map(card.holes.map((h) => [h.hole_number, h.par ?? undefined]));
  const score = new Map(card.player.scores.map((s) => [s.hole_number, s.strokes]));
  const holes = cardHoles(card);
  const nines = [holes.filter((n) => n <= 9), holes.filter((n) => n >= 10)].filter((n) => n.length);
  const hcp = hcpLine(card);

  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: "#fff", padding: "44px 56px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ fontSize: 54, fontWeight: 800, color: "#173B26" }}>{card.player.name}</div>
            {hcp ? <div style={{ fontSize: 28, color: "#173B26", marginTop: 4 }}>{hcp}</div> : null}
            <div style={{ fontSize: 26, color: "#555", marginTop: 10 }}>
              {`Game ${cardDate(card.date)} · ${COURSE_NAME}`}
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", background: GREEN, color: "#fff", borderRadius: 28, padding: "18px 30px" }}>
            <div style={{ fontSize: 22, opacity: 0.85 }}>Score</div>
            <div style={{ fontSize: 60, fontWeight: 800 }}>{scoreLine(card)}</div>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", marginTop: 26, gap: 12 }}>
          {nines.map((nine, i) => (
            <div key={i} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ display: "flex", background: GREEN, borderRadius: 28, padding: "8px 14px", color: "#fff", fontSize: 22, fontWeight: 800 }}>
                <div style={{ width: 90, display: "flex" }}>Hole</div>
                {nine.map((n) => (
                  <div key={n} style={{ flex: 1, display: "flex", justifyContent: "center" }}>{n}</div>
                ))}
              </div>
              <div style={{ display: "flex", padding: "0 14px", alignItems: "center", background: "#F4F5F4", borderRadius: 14, height: 40 }}>
                <div style={{ width: 90, display: "flex", fontSize: 22, color: "#555" }}>Par</div>
                {nine.map((n) => (
                  <div key={n} style={{ flex: 1, display: "flex", justifyContent: "center", fontSize: 22, color: "#555" }}>{info.get(n) ?? ""}</div>
                ))}
              </div>
              <div style={{ display: "flex", padding: "0 14px", alignItems: "center" }}>
                <div style={{ width: 90, display: "flex", fontSize: 22, fontWeight: 800, color: "#1D1D1F" }}>Score</div>
                {nine.map((n) => (
                  <div key={n} style={{ flex: 1, display: "flex", justifyContent: "center" }}>{cell(score.get(n), info.get(n))}</div>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", marginTop: "auto", fontSize: 28, color: "#555" }}>
          <div style={{ display: "flex", gap: 10 }}>
            CR <b style={{ color: "#1D1D1F" }}>{card.course_rating != null ? Number(card.course_rating).toFixed(1) : "–"}</b>
          </div>
          <div style={{ display: "flex", color: GREEN, fontWeight: 800 }}>TYB Golf</div>
          <div style={{ display: "flex", gap: 10 }}>
            Slope <b style={{ color: "#1D1D1F" }}>{card.slope_rating ?? "–"}</b>
          </div>
        </div>
      </div>
    ),
    { width: 1200, height: 630, headers: { "Cache-Control": "public, max-age=300" } },
  );
}
