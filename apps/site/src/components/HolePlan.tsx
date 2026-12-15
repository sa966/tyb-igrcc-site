import type { holeKinds } from '@/lib/schema';

type Kind = (typeof holeKinds)[number];

/** Smooth organic closed shape for bunkers, water and greens. Deterministic for a given seed. */
function blob(cx: number, cy: number, rx: number, ry: number, seed: number): string {
  const n = 40;
  const pts: string[] = [];
  for (let i = 0; i < n; i++) {
    const t = (i / n) * Math.PI * 2;
    const k = 1 + 0.1 * Math.sin(2 * t + seed) + 0.06 * Math.sin(3 * t + seed * 1.7) + 0.03 * Math.sin(5 * t + seed * 2.3);
    pts.push(`${i ? 'L' : 'M'}${(cx + rx * k * Math.cos(t)).toFixed(1)} ${(cy + ry * k * Math.sin(t)).toFixed(1)}`);
  }
  return pts.join(' ') + ' Z';
}

const INK = '#123524';
const C = { rough: '#DAE2C9', fair: '#BFD4B0', fairHi: '#CCDEC0', green: '#A3BD9C', sand: '#EBDDB3', sandLine: '#B89E58', water: '#B3D2D6', waterLine: '#7DAAB4', contour: '#C9C0A4' };

type TreeT = [number, number, number];
const Trees = ({ list }: { list: TreeT[] }) => (
  <>
    {list.map(([x, y, r], i) => (
      <g key={i}>
        <circle cx={x} cy={y} r={r} fill="#8FAE97" stroke="#5C8268" strokeWidth={0.8} />
        <circle cx={x - r * 0.1} cy={y - r * 0.15} r={r * 0.45} fill="#B9D0BE" opacity={0.8} />
      </g>
    ))}
  </>
);
const Bunker = ({ x, y, rx, ry, seed }: { x: number; y: number; rx: number; ry: number; seed: number }) => <path d={blob(x, y, rx, ry, seed)} fill={C.sand} stroke={C.sandLine} strokeWidth={0.9} />;
const Green = ({ x, y, rx, ry }: { x: number; y: number; rx: number; ry: number }) => (
  <g>
    <path d={blob(x, y, rx, ry, 1.4)} fill={C.green} stroke={INK} strokeOpacity={0.6} strokeWidth={1} />
    <path d={blob(x, y, rx * 0.62, ry * 0.6, 2.2)} fill="none" stroke="#6E8F6E" strokeOpacity={0.9} strokeWidth={0.7} />
    <path d={blob(x + 2, y + 1, rx * 0.28, ry * 0.26, 3.1)} fill="none" stroke="#6E8F6E" strokeOpacity={0.9} strokeWidth={0.7} />
    <path d={`M${x} ${y} L${x} ${y - 28}`} stroke={INK} strokeWidth={1.2} strokeLinecap="round" />
    <path d={`M${x} ${y - 28} L${x + 14} ${y - 23} L${x} ${y - 18} Z`} fill="#B4471F" stroke="#B4471F" strokeWidth={1} strokeLinejoin="round" />
  </g>
);
const Tee = ({ x, y }: { x: number; y: number }) => (
  <g>
    <rect x={x - 10} y={y} width={20} height={9} rx={2} fill="#fff" stroke={INK} strokeOpacity={0.6} strokeWidth={0.8} />
    <rect x={x - 10} y={y + 13} width={20} height={9} rx={2} fill="#C9962B" />
  </g>
);
const Arc = ({ y }: { y: number }) => <path d={`M44 ${y + 12} C 114.7 ${y - 5.3} 185.3 ${y - 5.3} 256 ${y + 12}`} fill="none" stroke="#7E5A0E" strokeOpacity={0.55} strokeWidth={1} strokeLinecap="round" strokeDasharray="3 5" />;
const Strip = ({ d, rough, fair, hi }: { d: string; rough: number; fair: number; hi?: number }) => (
  <g fill="none" strokeLinecap="round" strokeLinejoin="round">
    <path d={d} stroke={C.rough} strokeWidth={rough} />
    <path d={d} stroke={C.fair} strokeWidth={fair} />
    {hi && <path d={d} stroke={C.fairHi} strokeOpacity={0.9} strokeWidth={hi} />}
  </g>
);
const Aim = ({ d }: { d: string }) => <path d={d} fill="none" stroke={INK} strokeOpacity={0.8} strokeWidth={1.3} strokeLinecap="round" strokeDasharray="3 6" />;

/** A yardage-book style plan of a hole: rough, fairway, trees, bunkers, water, a contoured green, the aim line and tees. 300 x 330 units. */
export default function HolePlan({ kind, no = 1, flip = false, title, className }: { kind: Kind; no?: number; flip?: boolean; title?: string; className?: string }) {
  const s = (no % 7) * 0.6; // small per-hole variation of the organic shapes
  return (
    <svg className={className} viewBox="0 0 300 330" role="img" aria-label={title ?? `Illustrative plan of a ${kind} hole`}>
      <title>{title ?? `Illustrative plan of a ${kind} hole`}</title>
      <rect x={0.5} y={0.5} width={299} height={329} rx={14} fill="#F1ECDB" stroke={INK} strokeOpacity={0.14} />
      <g transform={flip ? 'translate(300 0) scale(-1 1)' : undefined}>
        <g>
          {[[190, 160, 1.1], [140, 118, 2.3], [90, 76, 3.7]].map(([rx, ry, sd], i) => (
            <path key={i} d={blob(150, 175, rx, ry, sd + s)} fill="none" stroke={C.contour} strokeOpacity={0.7} strokeWidth={0.8} />
          ))}
        </g>
        {kind === 'dogleg' && (
          <>
            <Strip d="M80 316 C 82 254, 110 214, 158 178 C 208 142, 236 112, 214 62" rough={86} fair={52} hi={20} />
            <Trees list={[[44, 196, 10], [34, 226, 8], [58, 242, 9], [66, 170, 8], [86, 126, 10], [100, 98, 8], [126, 70, 9], [270, 150, 9], [252, 180, 10], [276, 120, 7], [236, 214, 9], [204, 236, 8], [160, 262, 9], [110, 280, 8], [252, 40, 8], [30, 280, 9]]} />
            <Bunker x={172} y={74} rx={12} ry={8} seed={3 + s} />
            <Bunker x={254} y={90} rx={9} ry={14} seed={4 + s} />
            <Bunker x={118} y={152} rx={15} ry={9} seed={5 + s} />
            <Arc y={220} />
            <Arc y={160} />
            <Green x={214} y={52} rx={32} ry={24} />
            <Aim d="M80 312 C 40 214, 120 112, 206 58" />
            <Tee x={80} y={308} />
          </>
        )}
        {kind === 'carry' && (
          <>
            <path d={blob(150, 222, 190, 30, 6 + s)} fill={C.water} stroke={C.waterLine} strokeWidth={1} />
            <path d={blob(150, 226, 140, 16, 2 + s)} fill="none" stroke={C.waterLine} strokeOpacity={0.6} strokeWidth={0.7} />
            <Strip d="M150 320 L150 268" rough={70} fair={34} />
            <Strip d="M150 170 L150 96" rough={108} fair={66} hi={22} />
            <Trees list={[[40, 120, 10], [30, 150, 8], [52, 96, 9], [264, 120, 10], [272, 152, 8], [250, 96, 9], [48, 290, 9], [258, 286, 9], [22, 60, 8], [282, 60, 8], [86, 270, 7], [214, 270, 7]]} />
            <Bunker x={104} y={74} rx={13} ry={9} seed={3 + s} />
            <Bunker x={198} y={86} rx={12} ry={9} seed={4 + s} />
            <Bunker x={150} y={112} rx={20} ry={7} seed={5 + s} />
            <Arc y={250} />
            <Arc y={140} />
            <Green x={150} y={58} rx={40} ry={26} />
            <Aim d="M150 314 C 104 200, 124 110, 150 62" />
            <Tee x={150} y={308} />
          </>
        )}
        {kind === 'short' && (
          <>
            <Strip d="M150 320 L150 150" rough={78} fair={38} />
            <Trees list={[[36, 200, 11], [28, 236, 9], [48, 262, 9], [264, 196, 11], [274, 236, 9], [252, 264, 9], [40, 120, 10], [260, 120, 10], [60, 40, 8], [240, 40, 8], [20, 160, 8], [282, 160, 8]]} />
            <Bunker x={94} y={112} rx={16} ry={24} seed={3 + s} />
            <Bunker x={206} y={112} rx={16} ry={24} seed={4 + s} />
            <Bunker x={150} y={156} rx={30} ry={9} seed={5 + s} />
            <Arc y={250} />
            <Arc y={190} />
            <Green x={150} y={104} rx={44} ry={34} />
            <Aim d="M150 314 C 140 240, 148 170, 150 108" />
            <Tee x={150} y={308} />
          </>
        )}
      </g>
      <path d="M272 14 L278 32 L272 28 L266 32 Z" fill={INK} stroke={INK} strokeLinejoin="round" />
      <text x={272} y={44} textAnchor="middle" fontSize={9} fontFamily="var(--mono)" fill={INK}>
        N
      </text>
    </svg>
  );
}
