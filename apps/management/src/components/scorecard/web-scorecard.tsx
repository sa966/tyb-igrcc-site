import { COURSE_NAME, cardDate, cardHoles, hcpLine, scoreLine, type PublicCard } from "@/lib/scorecard";

/** Birdie or better → red circle (eagle gets a ring), bogey → blue square,
 *  double bogey or worse → navy square, par → plain. Same as the app. */
function Mark({ strokes, par }: { strokes: number; par?: number | null }) {
  const diff = par != null ? strokes - par : 0;
  const base = "inline-flex h-6 w-6 items-center justify-center text-[13px] font-extrabold";
  if (par == null || diff === 0) return <span className={`${base} text-[#1D1D1F]`}>{strokes}</span>;
  if (diff < 0) {
    const dot = <span className={`${base} rounded-full bg-[#E5202E] text-white`}>{strokes}</span>;
    return diff <= -2 ? <span className="inline-flex h-7 w-7 items-center justify-center rounded-full border-[1.5px] border-[#E5202E]">{dot}</span> : dot;
  }
  return <span className={`${base} rounded-[3px] text-white ${diff === 1 ? "bg-[#3D8BE0]" : "bg-[#1F4E8C]"}`}>{strokes}</span>;
}

function Nine({ card, holes, total }: { card: PublicCard; holes: number[]; total: string }) {
  const info = new Map(card.holes.map((h) => [h.hole_number, h]));
  const score = new Map(card.player.scores.map((s) => [s.hole_number, s]));
  const sum = (f: (n: number) => number | null | undefined) => {
    const vals = holes.map(f).filter((v): v is number => v != null);
    return vals.length ? vals.reduce((a, b) => a + b, 0) : "";
  };
  const stableford = card.scoring_format === "stableford";
  const cols = { gridTemplateColumns: `3.2rem repeat(${holes.length}, minmax(0, 1fr)) 2.2rem` };
  const row = (label: string, cell: (n: number) => React.ReactNode, tot: React.ReactNode, cls = "", labelCls = "text-[#8A8F8C] font-medium") => (
    <div className={`grid items-center rounded-xl px-1.5 py-2 text-[14px] ${cls}`} style={cols}>
      <span className={labelCls}>{label}</span>
      {holes.map((n) => (
        <span key={n} className="flex justify-center">{cell(n)}</span>
      ))}
      <span className="flex justify-center">{tot}</span>
    </div>
  );
  return (
    <div className="space-y-0.5">
      <div className="grid items-center rounded-full bg-[#1F8F45] px-1.5 py-2 text-[14px] font-extrabold text-white" style={cols}>
        <span className="pl-1.5">Hole</span>
        {holes.map((n) => (
          <span key={n} className="text-center">{n}</span>
        ))}
        <span className="text-center text-[12px]">{total}</span>
      </div>
      {row("HCP", (n) => <span className="text-[#8A8F8C]">{info.get(n)?.stroke_index ?? ""}</span>, null)}
      {row("Par", (n) => info.get(n)?.par ?? "", sum((n) => info.get(n)?.par), "bg-[#F4F5F4]", "text-[#1D1D1F] font-medium")}
      {row(
        "Score",
        (n) => {
          const s = score.get(n);
          return s ? <Mark strokes={s.strokes} par={info.get(n)?.par} /> : "";
        },
        <b>{sum((n) => score.get(n)?.strokes)}</b>,
        "",
        "text-[#1D1D1F] font-extrabold",
      )}
      {row("Net", (n) => <span className="text-[#8A8F8C]">{score.get(n)?.net ?? ""}</span>, <span className="text-[#8A8F8C]">{sum((n) => score.get(n)?.net)}</span>, "bg-[#F4F5F4]")}
      {stableford
        ? row("Pts", (n) => <b className="text-[#1F8F45]">{score.get(n)?.stableford_points ?? ""}</b>, <b className="text-[#1F8F45]">{sum((n) => score.get(n)?.stableford_points)}</b>)
        : null}
    </div>
  );
}

/** One player's card, laid out like the club's printed scorecard. */
export function WebScorecard({ card }: { card: PublicCard }) {
  const p = card.player;
  const holes = cardHoles(card);
  const front = holes.filter((n) => n <= 9);
  const back = holes.filter((n) => n >= 10);
  const initials = p.name.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase() ?? "").join("");
  const hcp = hcpLine(card);
  const date = cardDate(card.date);
  return (
    <article className="w-full max-w-xl space-y-5 rounded-3xl bg-white px-3 py-5 shadow-[0_24px_60px_-20px_rgba(18,53,36,0.35)] sm:px-5">
      <div className="flex items-center gap-4 px-1.5">
        {p.avatar_url ? (
          // eslint-disable-next-line @next/next/no-img-element -- remote profile photo from the club's storage
          <img src={p.avatar_url} alt="" className="h-16 w-16 rounded-full bg-[#F4F5F4] object-cover" />
        ) : (
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[#1F8F45] text-xl font-extrabold text-white">{initials}</div>
        )}
        <div>
          <h1 className="text-xl font-bold text-[#173B26]">{p.name}</h1>
          {hcp ? <p className="text-[15px] text-[#173B26]">{hcp}</p> : null}
        </div>
      </div>
      <div className="px-1.5">
        <p className="text-lg font-bold text-[#1D1D1F]">Game {date}</p>
        <div className="flex justify-between gap-3 text-sm text-[#444]">
          <span className="truncate">{COURSE_NAME}</span>
          <span>{date}</span>
        </div>
        {p.tee_box_name ? <p className="text-right text-sm text-[#444]">{p.tee_box_name}</p> : null}
      </div>
      {front.length ? <Nine card={card} holes={front} total="Out" /> : null}
      {back.length ? <Nine card={card} holes={back} total="In" /> : null}
      <div className="flex items-baseline justify-between px-1.5 text-[17px] text-[#444]">
        <span>
          CR <b className="text-[19px] text-[#1D1D1F]">{card.course_rating != null ? Number(card.course_rating).toFixed(1) : "–"}</b>
        </span>
        <span>
          Score <b className="text-[19px] text-[#1D1D1F]">{scoreLine(card)}</b>
        </span>
        <span>
          Slope <b className="text-[19px] text-[#1D1D1F]">{card.slope_rating ?? "–"}</b>
        </span>
      </div>
    </article>
  );
}
