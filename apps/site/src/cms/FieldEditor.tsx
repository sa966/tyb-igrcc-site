'use client';
import { useId, useState } from 'react';
import MediaPicker from './MediaPicker';
import { getIn, setIn, useDoc } from './useDoc';

type Path = (string | number)[];

const LABELS: Record<string, string> = {
  photo: 'Photograph', image: 'Photograph', cover: 'Cover photograph', shareImage: 'Share image (1200 × 630)',
  tribute: 'Life Patron and club officers', gallery: 'Event gallery', author: 'Patron name', role: 'Role or title', photos: 'Photos shown in the gallery', alt: 'Alternative text',
  officers: 'Club officers', impact: 'Our impact', items: 'Impact stories', figure: 'Figure', source: 'Source link',
  emphasis: 'Highlighted word', previewText: 'Local scoreboard notice', previewLink: 'Official live scoreboard link', previewPlans: 'Reference plans (local preview only)', previewPlansNote: 'Preview plans notice', previewFormNote: 'Preview application notice', previewAppNote: 'Local booking notice', sampleBadgeLabel: 'Sample availability badge', previewNotice: 'Local preview news notice', previewArticleNotice: 'Preview article notice', previewPost: 'Local preview article', imageUrl: 'Article image URL', publishedAt: 'Published date and time', summary: 'Article summary', price: 'Annual fee (NGN)', months: 'Membership duration (months)', benefits: 'Plan benefits',
  seo: 'Search and sharing', cta: 'Header button', eventId: 'Event shown', iosImage: 'iPhone capture', androidImage: 'Android capture', videoPoster: 'Video still', video: 'Video file',
  headlineA: 'Headline, first line', headlineB: 'Headline, second line (italic gold)', headingA: 'Heading, first line', headingB: 'Heading, second line', faded: 'Faded second sentence',
  appStoreUrl: 'App Store link', playStoreUrl: 'Google Play link', intervalMinutes: 'Minutes between times', daysAhead: 'Days offered', firstTee: 'First tee time', lastTee: 'Last tee time',
  maxPlayers: 'Most players per time', sampleLabel: 'Show sample badge while availability loads', sampleNote: 'Sample note', delayMs: 'Delay before it opens (ms)', enabled: 'Show the popups', x: 'X handle',
  newsInterests: 'Interest chips', captionIos: 'iPhone caption', captionAndroid: 'Android caption', captionVideo: 'Video caption', blocked: 'Blocked times', href: 'Link', n: 'Number', show: 'Shown', metersMen: 'Men (m)', metersWomen: 'Ladies (m)', index: 'Stroke index', par: 'Par', plan: 'Plan drawing',
  sentEyebrow: 'Sent screen: small label', sentLine: 'Sent screen: line under the reference', nearestHeading: 'Taken screen: nearest times heading', noOtherTimes: 'Taken screen: no other times', anotherDay: 'Taken screen: other days heading', chooseAnother: 'Taken screen: button',
  emptyLive: 'Empty: nothing live', emptyGroup: 'Empty: no cards in this group', emptyResults: 'Empty: no results yet', emptyView: 'Empty: nothing in this view', dropEyebrow: 'Ball-drop small label', dropBig: 'Ball-drop big number', newsInterestsLegend: 'Question above the interest chips', xLabel: 'X label (blank for none)', instagramLabel: 'Instagram label (blank for none)',
  crestAlt: 'Crest alt text', planNote: 'Note under the plan', plansHeading: 'Choose how you belong heading', plansNote: 'Note under the plans', plansEmpty: 'Message when no plans are available', dropLabel: 'Ball-drop label', dropLine: 'Ball-drop line', formSteps: 'Application steps',
  stepSeconds: 'Round tour: seconds per hole',
};
const human = (k: string) => LABELS[k] ?? k.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/^./, (c) => c.toUpperCase());

const IMAGE_KEYS = new Set(['photo', 'image', 'cover', 'shareImage', 'iosImage', 'androidImage', 'videoPoster', 'video']);
const LONG_KEYS = new Set(['text', 'intro', 'subline', 'statement', 'note', 'body', 'description', 'faded', 'consent', 'talk', 'planNote', 'holeNotePlaceholder', 'howText', 'footnote', 'plansNote', 'scorecardNote', 'legal', 'address', 'patronLine', 'credit', 'excerpt', 'successText', 'appText', 'newsText', 'newsSuccessText', 'afterNote', 'sentText', 'takenText', 'appNote', 'previewAppNote', 'previewText', 'previewPlansNote', 'previewFormNote', 'previewNotice', 'previewArticleNotice', 'formNote', 'patron']);
const NUMERIC = new Set(['par', 'metersMen', 'metersWomen', 'index', 'handicap', 'gross', 'net', 'delayMs', 'intervalMinutes', 'maxPlayers', 'daysAhead', 'no', 'stepSeconds']);

function optionsFor(path: Path, key: string): string[] | null {
  const p = path.join('.');
  if (key === 'plan') return ['dogleg', 'carry', 'short'];
  if (key === 'kind' && p.includes('events')) return ['kitty', 'tournament', 'open'];
  if (key === 'category' && p.includes('rows')) return ['men', 'ladies'];
  if (key === 'status') return ['draft', 'published'];
  return null;
}

type Common = { path: Path; label?: string; omit?: string[]; only?: string[] };

export function Fields({ path, label, omit = [], only }: Common) {
  const { draft } = useDoc();
  if (!draft) return null;
  const v = getIn(draft, path);
  return <Node path={path} k={String(path[path.length - 1] ?? '')} value={v} label={label} omit={omit} only={only} top />;
}

function Node({ path, k, value, label, omit = [], only, top }: { path: Path; k: string; value: unknown; label?: string; omit?: string[]; only?: string[]; top?: boolean }) {
  if (Array.isArray(value)) return <ArrayNode path={path} k={k} value={value} label={label} />;
  if (value !== null && typeof value === 'object') {
    const keys = Object.keys(value as object).filter((x) => !omit.includes(x) && (!only || only.includes(x)));
    const body = (
      <div className={top ? 'c-fields' : 'c-group-body'}>
        {keys.map((x) => (
          <Node key={x} path={[...path, x]} k={x} value={(value as Record<string, unknown>)[x]} />
        ))}
      </div>
    );
    if (top) return body;
    return (
      <fieldset className="c-group">
        <legend>{label ?? human(k)}</legend>
        {body}
      </fieldset>
    );
  }
  return <Leaf path={path} k={k} value={value} label={label} />;
}

function Leaf({ path, k, value, label }: { path: Path; k: string; value: unknown; label?: string }) {
  const { update, issues } = useDoc();
  const id = useId();
  const [pick, setPick] = useState(false);
  const text = label ?? human(k);
  const err = issues.find((i) => i.path === path.join('.'))?.message;
  const set = (v: unknown) => update((d) => setIn(d, path, v));
  const opts = optionsFor(path, k);

  if (typeof value === 'boolean') {
    return (
      <div className="c-row">
        <label className="c-switch">
          <input type="checkbox" checked={value} onChange={(e) => set(e.target.checked)} />
          <span aria-hidden="true" />
          {text}
        </label>
      </div>
    );
  }
  if (IMAGE_KEYS.has(k) && (typeof value === 'string')) {
    return <ImageSlot label={text} value={value} onChange={set} pick={pick} setPick={setPick} video={k === 'video'} />;
  }
  if (opts) {
    return (
      <div className="c-field">
        <label htmlFor={id}>{text}</label>
        <select id={id} className="c-input" value={String(value)} onChange={(e) => set(e.target.value)}>
          {opts.map((o) => (
            <option key={o} value={o}>
              {o[0].toUpperCase() + o.slice(1)}
            </option>
          ))}
        </select>
      </div>
    );
  }
  if (typeof value === 'number' || value === null || NUMERIC.has(k)) {
    return (
      <div className={`c-field ${err ? 'bad' : ''}`}>
        <label htmlFor={id}>{text}</label>
        <input id={id} className="c-input" inputMode="numeric" value={value === null || value === undefined ? '' : String(value)} placeholder={value === null ? 'Not set' : undefined} onChange={(e) => { const t = e.target.value.trim(); set(t === '' ? (typeof value === 'number' ? 0 : null) : Number.isFinite(Number(t)) ? Math.trunc(Number(t)) : value); }} />
        {err && <p className="c-err">{err}</p>}
      </div>
    );
  }
  const s = String(value ?? '');
  const long = LONG_KEYS.has(k) || s.length > 90 || s.includes('\n');
  return (
    <div className={`c-field ${err ? 'bad' : ''}`}>
      <label htmlFor={id}>{text}</label>
      {long ? <textarea id={id} className="c-input" rows={Math.min(8, Math.max(3, Math.ceil(s.length / 56)))} value={s} onChange={(e) => set(e.target.value)} /> : <input id={id} className="c-input" value={s} onChange={(e) => set(e.target.value)} />}
      {err && <p className="c-err">{err}</p>}
    </div>
  );
}

export function ImageSlot({ label, value, onChange, pick, setPick, video }: { label: string; value: string; onChange: (v: string) => void; pick: boolean; setPick: (v: boolean) => void; video?: boolean }) {
  const { draft } = useDoc();
  const m = draft?.media.find((x) => x.id === value);
  return (
    <div className="c-field">
      <span className="c-lbl">{label}</span>
      <div className="c-slot">
        <div className="c-thumb">{m && m.kind !== 'video' ? /* eslint-disable-next-line @next/next/no-img-element */ <img src={`/media/${m.file}`} alt="" /> : <span>{video && m ? 'Video' : 'None'}</span>}</div>
        <div className="c-slot-info">
          <b>{m ? m.id : 'No image'}</b>
          <small>{m?.alt}</small>
          <div className="c-slot-actions">
            {!video && (
              <button type="button" className="c-btn ghost sm" onClick={() => setPick(true)}>
                {m ? 'Replace' : 'Choose'}
              </button>
            )}
            {m && !video && (
              <button type="button" className="c-link" onClick={() => onChange('')}>
                Remove
              </button>
            )}
          </div>
        </div>
      </div>
      <MediaPicker open={pick} onClose={() => setPick(false)} onPick={onChange} current={value} title={`Choose: ${label}`} />
    </div>
  );
}

function ArrayNode({ path, k, value, label }: { path: Path; k: string; value: unknown[]; label?: string }) {
  const { update } = useDoc();
  const fixed = path.join('.') === 'course.holes';
  const officerList = path.join('.') === 'home.tribute.officers';
  const minimum = path.join('.') === 'membership.previewPlans' ? 1 : 0;
  const objs = value.length > 0 && typeof value[0] === 'object' && value[0] !== null;
  const edit = (fn: (arr: unknown[]) => void) => update((d) => fn(getIn(d, path) as unknown[]));
  const blank = (src: unknown): unknown => {
    if (typeof src === 'string') return '';
    if (typeof src === 'number') return 0;
    if (typeof src === 'boolean') return false;
    if (src === null) return null;
    if (Array.isArray(src)) return [];
    const o: Record<string, unknown> = {};
    for (const [kk, vv] of Object.entries(src as object)) o[kk] = kk === 'kind' || kk === 'plan' || kk === 'category' || kk === 'status' || kk === 'show' ? vv : blank(vv);
    return o;
  };
  const title = (it: unknown, i: number) => {
    if (typeof it === 'string') return it || `Item ${i + 1}`;
    const o = it as Record<string, unknown>;
    for (const key of ['title', 'name', 'label', 'no', 'n', 'slug', 'photo']) if (o[key] !== undefined && o[key] !== '') return String(o[key]);
    return `Item ${i + 1}`;
  };
  const blankItem = () => {
    if (value.length) return blank(value[value.length - 1]);
    if (officerList) return { role: 'Officer', name: '', photo: '' };
    if (path.join('.') === 'home.impact.items') return { figure: '', title: '', line: '', source: { label: 'Read report', href: '' } };
    return '';
  };
  return (
    <fieldset className="c-group">
      <legend>{label ?? human(k)}</legend>
      <ol className="c-list">
        {value.map((it, i) => (
          <li key={i} className="c-item">
            {objs ? (
              <details>
                <summary>
                  <span className="c-item-title">{title(it, i)}</span>
                  {!fixed && <Controls i={i} n={value.length} minimum={minimum} edit={edit} />}
                </summary>
                <div className="c-group-body">
                  {Object.keys(it as object).map((x) => (
                    <Node key={x} path={[...path, i, x]} k={x} value={(it as Record<string, unknown>)[x]} />
                  ))}
                </div>
              </details>
            ) : (
              <div className="c-strrow">
                <Leaf path={[...path, i]} k={`${human(k)} ${i + 1}`} value={it} label={`${human(k)} ${i + 1}`} />
                <Controls i={i} n={value.length} minimum={minimum} edit={edit} />
              </div>
            )}
          </li>
        ))}
      </ol>
      {!fixed && (
        <button type="button" className="c-btn ghost sm" onClick={() => edit((a) => a.push(blankItem()))}>
          {officerList ? 'Add officer' : 'Add'}
        </button>
      )}
    </fieldset>
  );
}

function Controls({ i, n, minimum = 0, edit }: { i: number; n: number; minimum?: number; edit: (fn: (a: unknown[]) => void) => void }) {
  const stop = (e: React.MouseEvent) => e.preventDefault();
  return (
    <span className="c-ctl" onClick={(e) => e.stopPropagation()}>
      <button type="button" aria-label="Move up" disabled={i === 0} onClick={(e) => { stop(e); edit((a) => { [a[i - 1], a[i]] = [a[i], a[i - 1]]; }); }}>↑</button>
      <button type="button" aria-label="Move down" disabled={i === n - 1} onClick={(e) => { stop(e); edit((a) => { [a[i + 1], a[i]] = [a[i], a[i + 1]]; }); }}>↓</button>
      <button type="button" aria-label="Remove" disabled={n <= minimum} onClick={(e) => { stop(e); edit((a) => { a.splice(i, 1); }); }}>×</button>
    </span>
  );
}
