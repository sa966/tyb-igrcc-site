'use client';
import { useEffect, useState } from 'react';
import BallDrop from './BallDrop';
import { useInView } from './hooks';

/** The closing flag and cup. The ball drops when it scrolls into view and again when the cup is pressed. */
export function FinaleCup() {
  const [ref, seen] = useInView<HTMLDivElement>(0.5);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (seen) setN(1);
  }, [seen]);
  return (
    <div ref={ref} className="fin-art" style={{ color: '#EDE8DC' }}>
      <BallDrop viewBox={[520, 520]} path="M 20 380 C 90 120, 280 90, 300 440" cup={{ x: 300, y: 450, w: 124 }} ballSize={32} play={n} flag={{ height: 250 }} onCupClick={() => setN((v) => v + 1)} label="Replay the ball drop" />
    </div>
  );
}
