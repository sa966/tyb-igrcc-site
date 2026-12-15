import { dateLabel } from "../features/player/home-data";

/** Display labels for backend enum values. Unknown values fall back to a
 *  sentence-cased version of the raw value rather than the raw snake_case. */

function humanize(value: string): string {
  const s = value.replace(/_/g, " ").trim().toLowerCase();
  return s ? s[0].toUpperCase() + s.slice(1) : "";
}

const norm = (v: string | null | undefined) => (v ?? "").trim().toLowerCase();

export function roundTypeLabel(type: string | null | undefined): string {
  switch (norm(type)) {
    case "regular":
      return "Regular round";
    case "tournament":
      return "Tournament";
    default:
      return humanize(type ?? "") || "Round";
  }
}

export function holeTypeLabel(holeType: string | null | undefined, holeCount?: number | null): string {
  switch (norm(holeType)) {
    case "full_18":
      return "18 holes";
    case "front_9":
      return "Front 9";
    case "back_9":
      return "Back 9";
    default:
      return holeCount ? `${holeCount} holes` : humanize(holeType ?? "");
  }
}

/** Hole numbers a round plays: front 9 → 1–9, back 9 → 10–18, else 1–count. */
export function roundHoleNumbers(holeType: string | null | undefined, holeCount?: number | null): number[] {
  const t = norm(holeType);
  const range = (from: number, n: number) => Array.from({ length: n }, (_, i) => from + i);
  if (t === "front_9") return range(1, 9);
  if (t === "back_9") return range(10, 9);
  if (t === "full_18") return range(1, 18);
  return range(1, holeCount && holeCount > 0 ? holeCount : 18);
}

export function scoringFormatLabel(format: string | null | undefined): string {
  switch (norm(format)) {
    case "stableford":
      return "Stableford";
    case "stroke":
    case "stroke_play":
      return "Stroke play";
    case "match_play":
      return "Match play";
    default:
      return humanize(format ?? "");
  }
}

export function tournamentStatusLabel(status: string | null | undefined): string {
  switch (norm(status)) {
    case "draft":
      return "Draft";
    case "open_registration":
      return "Open for registration";
    case "registration_closed":
      return "Registration closed";
    case "in_progress":
    case "active":
      return "In progress";
    case "completed":
      return "Completed";
    case "cancelled":
      return "Cancelled";
    default:
      return humanize(status ?? "");
  }
}

/** True when the tournament accepts entries (the API only allows
 *  registration while `open_registration`). */
export function isRegistrationOpen(status: string | null | undefined): boolean {
  return norm(status) === "open_registration";
}

/** True once play has started (or finished) — before then there is no
 *  current round and nothing "live" to show. */
export function hasTournamentStarted(status: string | null | undefined): boolean {
  const s = norm(status);
  return s === "" || s === "in_progress" || s === "active" || s === "completed";
}

export function tournamentFormatLabel(format: string | null | undefined): string {
  switch (norm(format)) {
    case "individual":
      return "Individual";
    case "pair":
    case "pairs":
      return "Pairs";
    case "team":
      return "Team";
    default:
      return humanize(format ?? "");
  }
}

export function registrationStatusLabel(status: string | null | undefined): string {
  switch (norm(status)) {
    case "confirmed":
      return "Confirmed";
    case "pending":
      return "Pending";
    case "waitlisted":
      return "Waitlisted";
    case "cancelled":
      return "Cancelled";
    default:
      return humanize(status ?? "");
  }
}

/** "22 May 2026 – 31 May 2026", or a single day; null when neither is set. */
export function dateRangeLabel(from: string | null | undefined, to: string | null | undefined): string | null {
  if (!from && !to) return null;
  if (!from || !to || from === to) return dateLabel(from ?? to);
  return `${dateLabel(from)} – ${dateLabel(to)}`;
}

/** Auto-generated round names end in the creating phone's date
 *  ("Stroke play · 28/09/2026"), which can disagree with the round's club-local
 *  `start_date`. Strip that suffix so the date is shown once, from start_date. */
export function roundDisplayName(name: string | null | undefined): string {
  const trimmed = (name ?? "").replace(/\s*·\s*\d{1,2}\/\d{1,2}\/\d{4}$/, "").trim();
  return trimmed || "Round";
}

/** A member's Membership ID: "TYB/" + their TYBID (E118 -> TYB/E118). */
export function membershipNo(tybid?: string | null): string {
  const t = (tybid ?? "").trim();
  return t ? `TYB/${t}` : "";
}
