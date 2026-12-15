import { router } from "expo-router";
import { openRoundInLiveScoring } from "./watch-relay";

/** Where a notification of this type should take the user, whether tapped
 *  from the in-app notification list or from an OS push notification while
 *  the app was backgrounded/killed. Types with no real destination in the
 *  app yet (tournaments, connections — neither has any mobile screen)
 *  intentionally map to nothing rather than a dead link.
 *
 *  Round-scoped types (invitation/update/score) return null here — those
 *  deeplink straight into the round via `handleRoundNotification` instead,
 *  which needs the round id out of the notification's `data`. */
export function destinationForNotificationType(type: string | undefined): string | null {
  switch (type) {
    case "round_invitation":
    case "round_update":
    case "score_update":
    case "round_started":
    case "live_score":
      return null;
    case "round_completed":
      return "/player";
    case "tournament_live_score":
      return null; // resolved with the tournament id, see handleTournamentNotification
    case "tournament_assignment":
      return null; // ditto — assignment deep-links to the tournament detail
    case "tournament_registration":
    case "tournament_registration_status":
    case "tournament_scoring_scope_updated":
      return null; // ditto
    case "tee_time_booking":
    case "tee_time_booking_expired":
    case "tee_time_reminder":
      return "/player/bookings";
    case "tee_time_payment_success":
    case "tee_time_payment_failed":
    case "payment_confirmed":
    case "membership_payment_pending":
      return "/player/transactions";
    case "membership_activated":
    case "membership_expiry_reminder":
    case "wallet_low_balance":
      return "/player/profile";
    case "club_news":
    case "broadcast":
      return "/player/news";
    case "booking_nudge":
    case "booking_reminder":
      return "/player/book";
    case "achievement_unlocked":
      return "/player/profile";
    case "support_reply":
    case "support_resolved":
      return "/player/support";
    default:
      return null;
  }
}

/** Route for a club-news item, by id. */
export function newsRoute(id: string): string {
  return `/player/news-detail?id=${encodeURIComponent(id)}`;
}

/** Route to the tee sheet, preselecting a day when given (YYYY-MM-DD). */
export function bookRoute(date?: string | null): string {
  return date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? `/player/book?date=${date}` : "/player/book";
}

/** Turn a backend `action_url` into an in-app route. The backend writes
 *  web-style paths (`/rounds/{id}`, `/club-news/{id}`, `/book?date=`);
 *  anything already under `/player/` is used as-is. Returns null for URLs
 *  with no screen in the app (handled by the type-based fallback). */
export function resolveActionUrl(actionUrl: string | null | undefined): string | null {
  if (!actionUrl) return null;
  const url = actionUrl.trim();
  const news = url.match(/^(?:\/player)?\/(?:club-news|news)\/([^/?#]+)/);
  if (news) return newsRoute(news[1]);
  if (url === "/club-news" || url === "/news") return "/player/news";
  if (url.startsWith("/player/")) return url;
  const support = url.match(/^\/support(?:\/requests)?\/([^/?#]+)\/?$/);
  if (support) return `/player/support-request?id=${encodeURIComponent(support[1])}`;
  const book = url.match(/^\/(?:book|tee[-_]times)\/?(?:\?(.*))?$/);
  if (book) {
    const date = new URLSearchParams(book[1] ?? "").get("date");
    return bookRoute(date);
  }
  if (url.startsWith("/bookings")) return "/player/bookings";
  if (url.startsWith("/profile") || url.startsWith("/achievements")) return "/player/profile";
  return null;
}

/** Open whatever a notification points at — the one routing decision used
 *  by push taps and by the in-app detail page's action button. Returns
 *  false when there's nowhere to go (caller decides what to do then). */
export async function openNotificationTarget(n: {
  type?: string;
  data?: unknown;
  action_url?: string | null;
}): Promise<boolean> {
  const data = (n.data && typeof n.data === "object" ? n.data : {}) as Record<string, unknown>;
  if (handleTournamentNotification(n.type, data)) return true;
  if (await handleRoundNotification(n.type, data)) return true;

  if (n.type === "club_news" || n.type === "broadcast") {
    const id = data.news_id ?? data.club_news_id;
    if (typeof id === "string" && id) {
      router.push(newsRoute(id) as never);
      return true;
    }
  }
  if (n.type === "booking_reminder" || n.type === "booking_nudge") {
    // The backend carries the day to book in the action_url
    // (`/player/book?date=…`); older payloads may have it in data.
    const fromUrl = resolveActionUrl(n.action_url);
    if (fromUrl && fromUrl.startsWith("/player/book")) {
      router.push(fromUrl as never);
      return true;
    }
    const date = typeof data.target_date === "string" ? data.target_date : null;
    router.push(bookRoute(date) as never);
    return true;
  }

  if ((n.type === "support_reply" || n.type === "support_resolved") && !resolveActionUrl(n.action_url)) {
    const id = data.request_id ?? data.support_request_id;
    if (typeof id === "string" && id) {
      router.push(`/player/support-request?id=${encodeURIComponent(id)}` as never);
      return true;
    }
  }

  const dest = resolveActionUrl(n.action_url) ?? destinationForNotificationType(n.type);
  if (!dest) return false;
  router.push(dest as never);
  return true;
}

/** Pull the round id out of a notification's `data` payload (backend sends
 *  `{ round_id, round_name, ... }` for every round-scoped notification). */
export function roundIdFromNotificationData(data: unknown): string | null {
  if (!data || typeof data !== "object") return null;
  const rid = (data as Record<string, unknown>).round_id;
  if (typeof rid === "string" && rid) return rid;
  if (typeof rid === "number" && rid > 0) return String(rid);
  return null;
}

/** For round-scoped notifications: load the round into live-scoring and open
 *  it. Returns true when it handled the tap (so callers skip the generic
 *  destination fallback). No-op for other types or when there's no round id. */
export async function handleRoundNotification(type: string | undefined, data: unknown): Promise<boolean> {
  if (type !== "round_invitation" && type !== "round_update" && type !== "score_update" && type !== "round_started" && type !== "live_score") return false;
  const roundId = roundIdFromNotificationData(data);
  if (!roundId) return false;
  await openRoundInLiveScoring(roundId);
  return true;
}

/** Pull the tournament id out of a notification's `data` payload (backend sends
 *  `{ tournament_id, tournament_name, round_number, ... }`). */
export function tournamentIdFromNotificationData(data: unknown): string | null {
  if (!data || typeof data !== "object") return null;
  const tid = (data as Record<string, unknown>).tournament_id;
  if (typeof tid === "string" && tid) return tid;
  if (typeof tid === "number" && tid > 0) return String(tid);
  return null;
}

/** Build the livescore route for a tournament live-score notification, scoped to
 *  a round when the notification names one. Returns null when there's no
 *  tournament id to route to. */
export function tournamentLivescoreRoute(data: unknown): string | null {
  const tournamentId = tournamentIdFromNotificationData(data);
  if (!tournamentId) return null;

  const raw = (data as Record<string, unknown> | null)?.tournament_name;
  const name = typeof raw === "string" && raw.trim() ? raw.trim() : "Tournament";
  const roundRaw = (data as Record<string, unknown> | null)?.round_number;
  const round = Number(roundRaw);

  const params = new URLSearchParams({
    tournamentId,
    tournamentName: name,
  });
  if (Number.isFinite(round) && round > 0) params.set("round", String(Math.floor(round)));

  return `/player/tournament-scoreboard?${params.toString()}`;
}

/** Build the route for a "you've been added/assigned to this tournament"
 *  notification. Marshals land on their scoring hub; players land on the
 *  tournament's standings. Returns null when there's no tournament id. */
export function tournamentAssignmentRoute(data: unknown): string | null {
  const tournamentId = tournamentIdFromNotificationData(data);
  if (!tournamentId) return null;
  const d = (data as Record<string, unknown> | null) ?? {};
  const nameRaw = d.tournament_name;
  const name = typeof nameRaw === "string" && nameRaw.trim() ? nameRaw.trim() : "Tournament";
  const role = typeof d.registration_role === "string" ? d.registration_role.toLowerCase() : "";

  if (role === "marshal" || role === "official") {
    return `/marshal/tournament-rounds?tournamentId=${encodeURIComponent(tournamentId)}&tournamentName=${encodeURIComponent(name)}`;
  }

  const params = new URLSearchParams({ tournamentId, tournamentName: name });
  const round = Number(d.round_number);
  if (Number.isFinite(round) && round > 0) params.set("round", String(Math.floor(round)));
  return `/player/tournament-scoreboard?${params.toString()}`;
}

/** For tournament-scoped live-score notifications: open the livescore for the
 *  tournament the notification is about. Returns true when it handled the tap. */
export function handleTournamentNotification(
  type: string | undefined,
  data: unknown,
): boolean {
  if (type === "tournament_live_score") {
    const route = tournamentLivescoreRoute(data);
    if (!route) return false;
    router.push(route as never);
    return true;
  }
  if (type === "tournament_assignment") {
    const route = tournamentAssignmentRoute(data);
    if (!route) return false;
    router.push(route as never);
    return true;
  }
  if (type === "tournament_registration" || type === "tournament_registration_status") {
    const route = tournamentAssignmentRoute(data);
    if (!route) return false;
    router.push(route as never);
    return true;
  }
  if (type === "tournament_scoring_scope_updated") {
    const route = tournamentAssignmentRoute(data);
    if (!route) return false;
    router.push(route as never);
    return true;
  }
  return false;
}
