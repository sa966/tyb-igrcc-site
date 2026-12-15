'use client';
import { useMemo, useRef, useState } from 'react';
import { uploadImage } from './MediaPicker';
import { Loading, SaveBar } from './ui';
import { useDoc } from './useDoc';

/** Where a media id is used: walk the whole document and collect the paths that hold it. */
function usedOn(node: unknown, id: string, path: string[] = [], out: string[] = []): string[] {
  if (node === id && path[0] !== 'media') out.push(path.join(' › '));
  else if (Array.isArray(node)) node.forEach((v, i) => usedOn(v, id, [...path, String(i)], out));
  else if (node && typeof node === 'object') for (const [k, v] of Object.entries(node)) if (k !== 'media') usedOn(v, id, [...path, k], out);
  return out;
}

export default function MediaLibrary() {
  const { draft, update, applyMedia, notify, save, dirty } = useDoc();
  const [tab, setTab] = useState<'all' | 'photo' | 'logo' | 'app'>('all');
  const [sel, setSel] = useState('');
  const [busy, setBusy] = useState(false);
  const up = useRef<HTMLInputElement>(null);
  const rep = useRef<HTMLInputElement>(null);
  const items = useMemo(() => (draft ? draft.media.filter((m) => m.kind !== 'video' && (tab === 'all' || m.kind === tab)) : []), [draft, tab]);
  if (!draft) return <Loading />;
  const cur = draft.media.find((m) => m.id === sel) ?? null;
  const uses = cur ? usedOn(draft, cur.id) : [];

  async function upload(files: FileList | File[] | null, replaceId?: string) {
    if (!files || !files.length) return;
    setBusy(true);
    try {
      for (const f of Array.from(files)) {
        const { record, rev } = await uploadImage(f, { replaceId });
        applyMedia(record, rev);
        setSel(record.id);
      }
      notify('ok', replaceId ? 'Image replaced everywhere it is used.' : 'Uploaded.');
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="c-head">
        <div>
          <h1 className="c-h1">Media library</h1>
          <p className="c-lead">Photographs, the crest and app captures. Replace a file and every place that uses it updates.</p>
        </div>
        <SaveBar label="Save alt text" />
      </div>
      <div className="c-tabs" role="tablist" aria-label="Filter">
        {([['all', 'All'], ['photo', 'Photographs'], ['logo', 'Logos and crest'], ['app', 'App captures']] as const).map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}>
            {l}
          </button>
        ))}
      </div>
      <div className="c-drop wide" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); void upload(e.dataTransfer.files); }}>
        <p>Drop photographs here, or choose files. JPG, PNG or WebP up to 10 MB.</p>
        <input ref={up} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => { void upload(e.target.files); e.target.value = ''; }} />
        <button type="button" className="c-btn primary" disabled={busy} onClick={() => up.current?.click()}>
          {busy ? 'Uploading…' : 'Choose files'}
        </button>
      </div>
      <div className={`c-media ${cur ? 'has-sel' : ''}`}>
        <ul className="c-tiles" aria-label="Images">
          {items.map((m) => (
            <li key={m.id}>
              <button type="button" className="c-tile" aria-pressed={m.id === sel} onClick={() => setSel(m.id)}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`/media/${m.file}`} alt="" loading="lazy" />
                <span>{m.id}</span>
                <small>{usedOn(draft, m.id).length ? `Used ${usedOn(draft, m.id).length}×` : 'Not used'}</small>
              </button>
            </li>
          ))}
        </ul>
        {cur && (
          <aside className="c-card c-detail" aria-label="Image details">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/media/${cur.file}`} alt={cur.alt} />
            <h2 className="c-h2" style={{ fontSize: 18 }}>{cur.id}</h2>
            <p className="c-muted small">{cur.file} · added {cur.added}</p>
            <div className="c-field">
              <label htmlFor="alt">Alt text (read aloud, and shown if the image fails)</label>
              <textarea id="alt" className="c-input" rows={3} value={cur.alt} onChange={(e) => update((d) => { const m = d.media.find((x) => x.id === cur.id); if (m) m.alt = e.target.value; })} />
            </div>
            <p className="c-lbl">Used on</p>
            {uses.length ? <ul className="c-uses">{uses.map((u) => <li key={u}>{u}</li>)}</ul> : <p className="c-muted small">Not used anywhere yet.</p>}
            <input ref={rep} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => { void upload(e.target.files, cur.id); e.target.value = ''; }} />
            <div className="c-slot-actions" style={{ marginTop: 14 }}>
              <button type="button" className="c-btn ghost sm" disabled={busy} onClick={() => rep.current?.click()}>Replace file</button>
              <button
                type="button"
                className="c-btn ghost sm danger"
                disabled={uses.length > 0 || cur.id === 'crest'}
                title={uses.length ? 'Remove it from the pages that use it first' : undefined}
                onClick={async () => {
                  update((d) => { d.media = d.media.filter((m) => m.id !== cur.id); });
                  setSel('');
                  notify('ok', 'Removed from the library. Press Save to keep this.');
                }}
              >
                Remove
              </button>
            </div>
            {dirty && <p className="c-muted small" style={{ marginTop: 10 }}>Unsaved changes. <button type="button" className="c-link" onClick={() => void save()}>Save now</button></p>}
          </aside>
        )}
      </div>
    </>
  );
}
