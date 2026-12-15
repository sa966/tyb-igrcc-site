'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import type { Content } from '@/lib/schema';

export type Issue = { path: string; message: string };
type Doc = {
  content: Content | null;
  draft: Content | null;
  dirty: boolean;
  saving: boolean;
  loadError: string;
  issues: Issue[];
  toast: { kind: 'ok' | 'err'; text: string } | null;
  update: (fn: (d: Content) => void) => void;
  save: (note?: string) => Promise<boolean>;
  revert: () => void;
  reload: () => Promise<void>;
  notify: (kind: 'ok' | 'err', text: string) => void;
  applyMedia: (record: Content['media'][number], rev: string) => void;
};

const Ctx = createContext<Doc | null>(null);
export const useDoc = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error('useDoc outside DocProvider');
  return c;
};

export function DocProvider({ children }: { children: React.ReactNode }) {
  const [content, setContent] = useState<Content | null>(null);
  const [draft, setDraft] = useState<Content | null>(null);
  const [rev, setRev] = useState('');
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [issues, setIssues] = useState<Issue[]>([]);
  const [toast, setToast] = useState<Doc['toast']>(null);
  const timer = useRef<number>(0);

  const notify = useCallback((kind: 'ok' | 'err', text: string) => {
    setToast({ kind, text });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), kind === 'ok' ? 3200 : 7000);
  }, []);

  const reload = useCallback(async () => {
    try {
      const r = await fetch('/api/cms/content', { cache: 'no-store' });
      if (r.status === 401) {
        window.location.href = '/cms/login';
        return;
      }
      const j = (await r.json()) as { content: Content; rev: string };
      setContent(j.content);
      setDraft(structuredClone(j.content));
      setRev(j.rev);
      setIssues([]);
      setLoadError('');
    } catch {
      setLoadError("Can't connect to the server. Check that it is running, then reload.");
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);

  const dirty = useMemo(() => !!content && !!draft && JSON.stringify(content) !== JSON.stringify(draft), [content, draft]);

  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [dirty]);

  const update = useCallback((fn: (d: Content) => void) => {
    setDraft((d) => {
      if (!d) return d;
      const n = structuredClone(d);
      fn(n);
      return n;
    });
  }, []);

  const save = useCallback(
    async (note?: string) => {
      if (!draft) return false;
      setSaving(true);
      try {
        const r = await fetch('/api/cms/content', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content: draft, rev, note }) });
        const j = (await r.json()) as { content?: Content; rev?: string; error?: string; issues?: Issue[] };
        if (!r.ok) {
          setIssues(j.issues ?? []);
          notify('err', j.issues?.length ? `${j.error}: ${j.issues[0].path} ${j.issues[0].message}` : j.error || 'Could not save');
          return false;
        }
        setContent(j.content!);
        setDraft(structuredClone(j.content!));
        setRev(j.rev!);
        setIssues([]);
        notify('ok', 'Saved. The site shows this on its next page load.');
        return true;
      } catch {
        notify('err', "Can't connect to the server. Your changes are still here.");
        return false;
      } finally {
        setSaving(false);
      }
    },
    [draft, rev, notify],
  );

  /** After an upload the server already stored the record; mirror it locally without touching other unsaved edits. */
  const applyMedia = useCallback((record: Content['media'][number], newRev: string) => {
    const put = (c: Content | null) => {
      if (!c) return c;
      const n = structuredClone(c);
      const i = n.media.findIndex((m) => m.id === record.id);
      if (i >= 0) n.media[i] = record;
      else n.media.push(record);
      return n;
    };
    setContent(put);
    setDraft(put);
    setRev(newRev);
  }, []);

  const revert = useCallback(() => content && setDraft(structuredClone(content)), [content]);

  const value: Doc = { content, draft, dirty, saving, loadError, issues, toast, update, save, revert, reload, notify, applyMedia };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Read/write a value deep inside the draft by path. */
export function getIn(obj: unknown, path: (string | number)[]): unknown {
  return path.reduce<unknown>((o, k) => (o == null ? undefined : (o as Record<string | number, unknown>)[k]), obj);
}
export function setIn(obj: unknown, path: (string | number)[], value: unknown) {
  let o = obj as Record<string | number, unknown>;
  for (let i = 0; i < path.length - 1; i++) o = o[path[i]] as Record<string | number, unknown>;
  o[path[path.length - 1]] = value;
}
