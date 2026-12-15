import Photo from './Photo';

/** Opening of an inner page: eyebrow, large title, intro, and an optional circular photograph inside a gold ring. */
export default function PageHead({ eyebrow, title, intro, photo, children, art, solo }: { solo?: boolean; eyebrow: string; title: [string, string]; intro: string; photo?: string; children?: React.ReactNode; art?: React.ReactNode }) {
  return (
    <header className="page-head">
      <div className="wrap" style={solo ? { gridTemplateColumns: '1fr' } : undefined}>
        <div>
          {eyebrow && <p className="eyebrow">{eyebrow}</p>}
          <h1>
            {title[0]}
            <br />
            {title[1]}
          </h1>
          <p className="lede">{intro}</p>
          {children}
        </div>
        {art ??
          (photo ? (
            <div className="ph-art">
              <span className="ph-ring" aria-hidden="true" />
              <Photo id={photo} shape="circle" sizes="(max-width: 900px) 80vw, 40vw" priority />
            </div>
          ) : null)}
      </div>
    </header>
  );
}
