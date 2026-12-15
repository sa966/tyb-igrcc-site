'use client';
import { useEffect, useState } from 'react';
import BallDrop from './BallDrop';
import BookingPanel from './BookingPanel';
import { Arrow, SmartLink } from './ui';

type Props = {
  headlineA: string;
  headlineB: string;
  subline: string;
  primary: { label: string; href: string };
  secondary: { label: string; href: string };
  bookHeading: string;
  maxPlayers: number;
  days: string[];
  sample: boolean;
  photoMain: React.ReactNode;
};

const DESK = { viewBox: [1440, 900] as [number, number], path: 'M 884 470 C 786 484, 770 640, 842 722', cup: { x: 842, y: 734, w: 64 }, ball: 26, flag: { height: 78 } };
const MOB = { viewBox: [390, 430] as [number, number], path: 'M 150 70 C 66 150, 104 300, 206 352', cup: { x: 206, y: 362, w: 72 }, ball: 24 };

export default function Hero(p: Props) {
  const [play, setPlay] = useState(0);

  useEffect(() => {
    const t = window.setTimeout(() => setPlay(1), 650);
    return () => window.clearTimeout(t);
  }, []);

  const replay = () => {
    setPlay((n) => n + 1);
  };

  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-bg" aria-hidden="true">
        {p.photoMain}
        <span className="hero-veil" />
      </div>
      <div className="hero-stage">
        <div className="hero-copy">
          <h1 id="hero-title">
            {p.headlineA}
            <em>{p.headlineB}</em>
          </h1>
          <p className="sub">{p.subline}</p>
          <div className="ctas">
            <SmartLink href={p.primary.href} className="btn btn-fill btn-lg">
              {p.primary.label}
            </SmartLink>
            {p.secondary.label.trim() && p.secondary.href.trim() && (
              <SmartLink href={p.secondary.href} className="link">
                {p.secondary.label}
                <Arrow />
              </SmartLink>
            )}
          </div>
        </div>

        <div className="hero-art">
          <span className="hole-tag a-hole" aria-hidden="true">Hole 01</span>
          <div className="a-drop a-desk">
            <BallDrop viewBox={DESK.viewBox} path={DESK.path} cup={DESK.cup} ballSize={DESK.ball} play={play} flag={DESK.flag} onCupClick={replay} label="Replay the ball drop" />
          </div>
          <div className="a-drop a-mob">
            <BallDrop viewBox={MOB.viewBox} path={MOB.path} cup={MOB.cup} ballSize={MOB.ball} play={play} onCupClick={replay} label="Replay the ball drop" />
          </div>
        </div>

        <div className="hero-panel">
          <BookingPanel heading={p.bookHeading} days={p.days} sample={p.sample} maxPlayers={p.maxPlayers} />
        </div>
        <a href="#club" className="scroll-hint" aria-label="Scroll to the club">
          <svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true">
            <path d="M11 3v16M4 12l7 7 7-7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </a>
      </div>
    </section>
  );
}
