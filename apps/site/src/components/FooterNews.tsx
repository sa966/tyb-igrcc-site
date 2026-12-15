'use client';
import { useState } from 'react';
import BallDrop from './BallDrop';

/** The footer sign-up: a ball drops into a small cup, then the club-news dialog opens. */
export default function FooterNews({ label, prompt, button }: { label: string; prompt: string; button: string }) {
  const [n, setN] = useState(0);
  return (
    <div className="foot-news">
      <div className="foot-cup" aria-hidden="true">
        <BallDrop viewBox={[200, 90]} path="M 20 28 C 40 -6, 100 -6, 118 56" cup={{ x: 118, y: 62, w: 70 }} ballSize={16} play={n} duration={1100} onLanded={() => window.dispatchEvent(new CustomEvent('tyb:open-news'))} />
      </div>
      <div>
        <p className="eyebrow on-deep" style={{ marginBottom: 6 }}>
          {label}
        </p>
        <p className="foot-prompt">{prompt}</p>
      </div>
      <button type="button" className="btn btn-bone" onClick={() => setN((v) => v + 1)}>
        {button}
      </button>
    </div>
  );
}
