/** Rules for the two load popups: the app download, then the club-news sign-up. Pure, so it can be tested without a browser. */
export type Stage = 'none' | 'app' | 'news' | 'success';

export interface KV {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export const KEYS = {
  appSeen: 'tyb.popup.app', // sessionStorage: the app popup has been shown or closed this session
  newsSeen: 'tyb.popup.news', // sessionStorage: the news popup has been closed this session
  newsDismissedAt: 'tyb.news.dismissedAt', // localStorage: epoch ms
  subscribed: 'tyb.news.subscribed', // localStorage: "1"
} as const;

export const NEWS_SNOOZE_MS = 7 * 24 * 60 * 60 * 1000;

export interface Env {
  enabled: boolean;
  pathname: string;
  session: KV;
  local: KV;
  now: number;
}

const safeGet = (kv: KV, k: string) => {
  try {
    return kv.getItem(k);
  } catch {
    return null;
  }
};
const safeSet = (kv: KV, k: string, v: string) => {
  try {
    kv.setItem(k, v);
  } catch {}
};

export const isCms = (pathname: string) => pathname === '/cms' || pathname.startsWith('/cms/');

export function newsEligible(env: Env): boolean {
  if (!env.enabled || isCms(env.pathname)) return false;
  if (safeGet(env.local, KEYS.subscribed) === '1') return false;
  if (safeGet(env.session, KEYS.newsSeen) === '1') return false;
  const at = Number(safeGet(env.local, KEYS.newsDismissedAt));
  if (at && env.now - at < NEWS_SNOOZE_MS) return false;
  return true;
}

/** Which popup to open on first load of a session. */
export function initialStage(env: Env): Stage {
  if (!env.enabled || isCms(env.pathname)) return 'none';
  if (safeGet(env.session, KEYS.appSeen) === '1') return 'none';
  return 'app';
}

/** Called when the app popup is closed or a store button is chosen. */
export function afterApp(env: Env): Stage {
  safeSet(env.session, KEYS.appSeen, '1');
  return newsEligible(env) ? 'news' : 'none';
}

/** Called when the news popup is dismissed without subscribing. */
export function afterNewsDismiss(env: Env): Stage {
  safeSet(env.session, KEYS.newsSeen, '1');
  safeSet(env.local, KEYS.newsDismissedAt, String(env.now));
  return 'none';
}

export function afterSubscribed(env: Env): Stage {
  safeSet(env.session, KEYS.newsSeen, '1');
  safeSet(env.local, KEYS.subscribed, '1');
  return 'success';
}

export function resetPopups(env: Pick<Env, 'session' | 'local'>) {
  for (const k of [KEYS.appSeen, KEYS.newsSeen]) env.session.removeItem(k);
  for (const k of [KEYS.newsDismissedAt, KEYS.subscribed]) env.local.removeItem(k);
}

export const validEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());
