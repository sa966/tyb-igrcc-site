'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Fields } from './FieldEditor';
import { Loading, SaveBar } from './ui';
import { useDoc } from './useDoc';
import { getPageEditorSections, MEMBERSHIP_PLAN_FIELDS, pageSectionLabel } from './page-sections';

/** Scales a 1280px wide page down to the width of its box. */
function Preview({ src, nonce }: { src: string; nonce: number }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(480);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  const scale = w / 1280;
  return (
    <div ref={box} className="c-preview" style={{ height: Math.round(scale * 900) }}>
      <iframe key={nonce} title="Page preview" src={`${src}${src.includes('?') ? '&' : '?'}preview=1`} style={{ width: 1280, height: 900, transform: `scale(${scale})` }} />
    </div>
  );
}

export default function PageEditor({ pageKey, title, path, omit }: { pageKey: string; title: string; path: string; omit: string[] }) {
  const { draft, dirty, save } = useDoc();
  const [section, setSection] = useState('');
  const [nonce, setNonce] = useState(0);
  const obj = draft ? ((draft as unknown as Record<string, Record<string, unknown>>)[pageKey]) : null;
  const { keys, scalars } = obj ? getPageEditorSections(pageKey, obj, omit) : { keys: [], scalars: [] };
  useEffect(() => {
    if (!section && keys.length) {
      const requested = new URLSearchParams(window.location.search).get('section');
      const requestedSection = requested === 'plans' && keys.includes('__plans') ? '__plans' : requested;
      setSection(requestedSection && keys.includes(requestedSection) ? requestedSection : keys[0]);
    }
  }, [keys, pageKey, section]);
  if (!draft || !obj) return <Loading />;
  const cur = keys.includes(section) ? section : keys[0];
  const scalar = cur === '__text';
  const plans = cur === '__plans';
  return (
    <>
      <div className="c-head">
        <div>
          <p className="c-crumbs"><Link href="/cms/pages" className="c-link">Pages</Link> / {title}</p>
          <h1 className="c-h1">{title}</h1>
        </div>
        <SaveBar label="Save and publish" extra={<button type="button" className="c-btn ghost" onClick={() => setNonce((n) => n + 1)}>Reload preview</button>} />
      </div>
      <div className="c-editor">
        <nav className="c-sections" aria-label="Sections">
          <p className="c-lbl">Sections</p>
          {keys.map((k) => (
            <button key={k} type="button" aria-current={k === cur ? 'true' : undefined} onClick={() => setSection(k)}>
              {pageSectionLabel(k)}
            </button>
          ))}
        </nav>
        <div className="c-preview-col">
          <p className="c-lbl">Preview <small>(shows the saved version)</small></p>
          <Preview src={path} nonce={nonce} />
          {dirty && <p className="c-muted small">You have unsaved changes. Save, then reload the preview.</p>}
        </div>
        <section className="c-form" aria-label={`${pageSectionLabel(cur)} fields`}>
          <h2 className="c-h2">{pageSectionLabel(cur)}</h2>
          {pageKey === 'home' && cur === 'tribute' && (
            <p className="c-muted small" style={{ margin: '0 0 18px' }}>
              Update officer names, roles, order and portraits here. Choose an existing image or upload a new portrait, then save and publish to update the homepage.
            </p>
          )}
          {scalar ? <Fields path={[pageKey]} only={scalars} /> : plans ? <Fields path={[pageKey]} only={MEMBERSHIP_PLAN_FIELDS} /> : <Fields path={[pageKey, cur]} />}
        </section>
      </div>
    </>
  );
}

