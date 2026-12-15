import { backendGet, pick, rec, str } from './backend';

export type TopRow = { pos: string; name: string; toPar: string; thru: string };
export type LiveBoard = {
  tournament: { id: string; name: string; live: boolean; start: string; end: string } | null;
  top: TopRow[];
  updatedAt: string;
};
export const EMPTY_BOARD: LiveBoard = { tournament: null, top: [], updatedAt: '' };

export const isLive = (status: string) => /progress|live|ongoing|started/i.test(status);

type Listed = { id: string; name: string; status: string; start: string; end: string };

/** Public tournaments, live ones first, then the most recently started. */
export async function listTournaments(): Promise<Listed[] | null> {
  const r = await backendGet<unknown[]>('/tournaments/scoreboards/all/', 10);
  if (!r || !Array.isArray(r.data)) return null;
  const list = r.data
    .map((x) => {
      const o = rec(x);
      return { id: str(pick(o, 'tournament_id', 'tournamentId', 'id')), name: str(o.name), status: str(o.status), start: str(pick(o, 'start_date', 'startDate')), end: str(pick(o, 'end_date', 'endDate')) };
    })
    .filter((t) => t.id);
  return list.sort((a, b) => Number(isLive(b.status)) - Number(isLive(a.status)) || b.start.localeCompare(a.start));
}

export type Entry = { pos: string; name: string; toPar: string; thru: string; today: string; total: string; scored: boolean; photo: string };
export type Board = { id: string; name: string; status: string; rounds: { name: string; complete: boolean }[]; entries: Entry[] };

export function mapBoard(raw: unknown): Board | null {
  const d = rec(raw);
  if (!d.tournament && !d.entries) return null;
  const t = rec(d.tournament);
  const entries = (Array.isArray(d.entries) ? d.entries : []).map((e) => {
    const o = rec(e);
    const p = rec(o.player);
    return {
      pos: str(pick(o, 'position_label', 'positionLabel'), '–'),
      name: str(pick(p, 'display_name', 'displayName')) || [str(pick(p, 'first_name', 'firstName')), str(pick(p, 'last_name', 'lastName'))].filter(Boolean).join(' ') || 'Player',
      toPar: str(pick(o, 'to_par_label', 'toParLabel'), '–'),
      thru: str(o.thru, '–'),
      today: str(pick(o, 'today_label', 'todayLabel'), ''),
      total: str(pick(o, 'total_strokes', 'totalStrokes'), ''),
      scored: pick(o, 'has_score', 'hasScore') !== false,
      photo: str(pick(p, 'profile_image_url', 'profileImageUrl')),
    };
  });
  const rounds = (Array.isArray(d.rounds) ? d.rounds : []).map((r) => {
    const o = rec(r);
    return { name: str(o.name, `Round ${str(pick(o, 'round_number', 'roundNumber'))}`), complete: Boolean(pick(o, 'is_complete', 'isComplete')) };
  });
  return { id: str(t.id), name: str(t.name), status: str(t.status), rounds, entries };
}

export async function getBoard(id: string, revalidate = 10): Promise<Board | null> {
  if (!/^[A-Za-z0-9-]{1,64}$/.test(id)) return null;
  const r = await backendGet<unknown>(`/tournaments/${id}/scoreboard/`, revalidate);
  return r ? mapBoard(r.data) : null;
}

/** The tournament to show on the home page: the one in progress, else the latest public one with scores. */
export async function liveBoard(): Promise<LiveBoard> {
  const list = await listTournaments();
  if (!list || list.length === 0) return { ...EMPTY_BOARD, updatedAt: new Date().toISOString() };
  for (const t of list.slice(0, 3)) {
    const b = await getBoard(t.id, 5);
    const scored = b?.entries.filter((e) => e.scored) ?? [];
    if (b && scored.length) {
      return {
        tournament: { id: t.id, name: b.name || t.name, live: isLive(b.status || t.status), start: t.start, end: t.end },
        top: scored.slice(0, 3).map((e) => ({ pos: e.pos, name: e.name, toPar: e.toPar, thru: e.thru })),
        updatedAt: new Date().toISOString(),
      };
    }
  }
  const t = list[0];
  return { tournament: { id: t.id, name: t.name, live: isLive(t.status), start: t.start, end: t.end }, top: [], updatedAt: new Date().toISOString() };
}
