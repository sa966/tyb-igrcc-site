/** Organic contour rings, like a map of a hill. Purely decorative. */
export default function Terrain({ n = 14, r0 = 34, step = 34, seed = 1.3, sx = 1.25, alpha = 0.3, className = '' }: { n?: number; r0?: number; step?: number; seed?: number; sx?: number; alpha?: number; className?: string }) {
  const W = (r0 + n * step) * 2 * sx * 1.2;
  const H = (r0 + n * step) * 2 * 0.82 * 1.2;
  const cx = W / 2;
  const cy = H / 2;
  const rings = Array.from({ length: n }, (_, i) => {
    const R = r0 + i * step;
    const pts: string[] = [];
    for (let j = 0; j < 96; j++) {
      const th = (j / 96) * Math.PI * 2;
      const rr = R * (1 + 0.07 * Math.sin(2 * th + seed + i * 0.12) + 0.045 * Math.sin(3 * th + seed * 1.7 + i * 0.2) + 0.025 * Math.sin(5 * th + seed * 2.3 + i * 0.31));
      pts.push(`${j ? 'L' : 'M'}${(cx + rr * Math.cos(th) * sx).toFixed(1)} ${(cy + rr * Math.sin(th) * 0.82).toFixed(1)}`);
    }
    return { d: pts.join(' ') + ' Z', o: alpha * (1 - i / (n + 3)), w: i % 5 === 0 ? 1.4 : 0.9 };
  });
  return (
    <svg className={className} viewBox={`0 0 ${W} ${H}`} aria-hidden="true" focusable="false" preserveAspectRatio="xMidYMid slice">
      {rings.map((r, i) => (
        <path key={i} d={r.d} fill="none" stroke="#C9962B" strokeOpacity={r.o} strokeWidth={r.w} />
      ))}
    </svg>
  );
}
