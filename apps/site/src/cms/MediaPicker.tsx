'use client';
import { useEffect, useRef, useState } from 'react';
import Dialog, { CloseButton } from '@/components/Dialog';
import { useDoc } from './useDoc';

export async function uploadImage(file: File, extra: { alt?: string; replaceId?: string } = {}) {
  const fd = new FormData();
  fd.set('file', file);
  if (extra.alt) fd.set('alt', extra.alt);
  if (extra.replaceId) fd.set('replaceId', extra.replaceId);
  const r = await fetch('/api/cms/media', { method: 'POST', body: fd });
  const j = (await r.json().catch(() => ({}))) as { error?: string; id?: string; record?: { id: string; file: string; alt: string; kind: 'photo' | 'logo' | 'video' | 'app'; added: string }; rev?: string };
  if (!r.ok || !j.record || !j.rev) throw new Error(j.error || 'Upload failed');
  return { record: j.record, rev: j.rev };
}

/** Modal to choose an image from the library, or upload a new one. */
export default function MediaPicker({ open, onClose, onPick, current, title = 'Choose an image' }: { open: boolean; onClose: () => void; onPick: (id: string) => void; current?: string; title?: string }) {
  const { draft, applyMedia, notify } = useDoc();
  const [q, setQ] = useState('');
  const [tab, setTab] = useState<'library' | 'upload'>('library');
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (open) {
      setQ('');
      setTab('library');
    }
  }, [open]);
  if (!open || !draft) return null;
  const items = draft.media.filter((m) => m.kind !== 'video' && (m.id + m.alt).toLowerCase().includes(q.toLowerCase()));

  async function onFile(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    try {
      const { record, rev } = await uploadImage(f);
      applyMedia(record, rev);
      onPick(record.id);
      onClose();
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} labelledBy="mp-title" className="c-dlg">
      <CloseButton onClick={onClose} />
      <div className="c-dlg-in">
        <h2 id="mp-title" className="c-h2">
          {title}
        </h2>
        <div className="c-tabs" role="tablist">
          {(['library', 'upload'] as const).map((t) => (
            <button key={t} role="tab" type="button" aria-selected={tab === t} onClick={() => setTab(t)}>
              {t === 'library' ? 'Library' : 'Upload new'}
            </button>
          ))}
        </div>
        {tab === 'library' ? (
          <>
            <input className="c-input" type="search" placeholder="Search images" aria-label="Search images" value={q} onChange={(e) => setQ(e.target.value)} data-autofocus />
            <ul className="c-tiles picker" aria-label="Images">
              {items.map((m) => (
                <li key={m.id}>
                  <button type="button" className="c-tile" aria-pressed={m.id === current} onClick={() => { onPick(m.id); onClose(); }}>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={`/media/${m.file}`} alt="" loading="lazy" />
                    <span>{m.id}</span>
                  </button>
                </li>
              ))}
              {items.length === 0 && <li className="c-muted">No images match.</li>}
            </ul>
            <button type="button" className="c-btn ghost" onClick={() => { onPick(''); onClose(); }}>
              No image
            </button>
          </>
        ) : (
          <div className="c-drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); void onFile(e.dataTransfer.files[0]); }}>
            <p>Drop a photograph here, or choose a file. JPG, PNG or WebP up to 10 MB.</p>
            <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => void onFile(e.target.files?.[0])} />
            <button type="button" className="c-btn primary" disabled={busy} onClick={() => file.current?.click()}>
              {busy ? 'Uploading…' : 'Choose file'}
            </button>
          </div>
        )}
      </div>
    </Dialog>
  );
}
