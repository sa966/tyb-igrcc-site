'use client';
import { useDoc } from './useDoc';

export function SaveBar({ label = 'Save changes', extra }: { label?: string; extra?: React.ReactNode }) {
  const { dirty, saving, save, revert } = useDoc();
  return (
    <div className="c-savebar" data-dirty={dirty}>
      <span className="c-savestate">{dirty ? 'Unsaved changes' : 'All changes saved'}</span>
      {extra}
      <button type="button" className="c-btn ghost" disabled={!dirty || saving} onClick={revert}>
        Discard
      </button>
      <button type="button" className="c-btn primary" disabled={!dirty || saving} onClick={() => void save()}>
        {saving ? 'Saving…' : label}
      </button>
    </div>
  );
}

export function Toast() {
  const { toast } = useDoc();
  if (!toast) return null;
  return (
    <div className={`c-toast ${toast.kind}`} role={toast.kind === 'err' ? 'alert' : 'status'}>
      {toast.text}
    </div>
  );
}

export function Loading() {
  const { loadError } = useDoc();
  return <p className="c-muted" role="status">{loadError || 'Loading…'}</p>;
}

export function Badge({ kind, children }: { kind: 'ok' | 'draft' | 'new' | 'warn' | 'sample'; children: React.ReactNode }) {
  return <span className={`c-badge ${kind}`}>{children}</span>;
}
