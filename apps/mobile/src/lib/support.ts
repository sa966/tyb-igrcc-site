import type { ChipTone } from "@tyb/ui-native";
import { client } from "./client";
import { serverErrorCode } from "./errors";
import { clubTodayISO, formatClubClock } from "./club-time";
import { dateLabel } from "../features/player/home-data";

// Local types until @tyb/schema ships the support types.

export type SupportCategory = "refund" | "booking" | "payment" | "membership" | "app" | "other";
export type SupportStatus = "open" | "in_progress" | "resolved" | "closed";

export interface SupportBookingSummary {
  id: string;
  booking_reference: string | null;
  tee_date: string | null;
  tee_time: string | null;
  total_price: number | null;
  booking_status: string | null;
}

export interface SupportPaymentSummary {
  id: string;
  reference: string | null;
  amount: number | null;
  status: string | null;
}

export interface SupportMessage {
  id: string;
  author_role: "golfer" | "staff";
  author_name: string | null;
  body: string;
  created_at: string;
}

export interface SupportRequest {
  id: string;
  reference: string;
  category: SupportCategory;
  subject: string;
  message: string;
  status: SupportStatus;
  booking_id: string | null;
  payment_id: string | null;
  booking: SupportBookingSummary | null;
  payment: SupportPaymentSummary | null;
  created_at: string;
  updated_at: string;
  last_message_at: string;
  resolved_at: string | null;
  messages: SupportMessage[];
}

export interface CreateSupportRequestPayload {
  category: SupportCategory;
  subject?: string;
  message: string;
  booking_id?: string;
  payment_id?: string;
}

export const SUPPORT_MESSAGE_MAX = 4000;
export const SUPPORT_SUBJECT_MAX = 120;

export const SUPPORT_CATEGORIES: { value: SupportCategory; label: string }[] = [
  { value: "refund", label: "Refund" },
  { value: "booking", label: "Booking" },
  { value: "payment", label: "Payment" },
  { value: "membership", label: "Membership" },
  { value: "app", label: "App problem" },
  { value: "other", label: "Other" },
];

const CATEGORY_VALUES = new Set<string>(SUPPORT_CATEGORIES.map((c) => c.value));
const STATUS_VALUES = new Set<string>(["open", "in_progress", "resolved", "closed"]);

export function isSupportCategory(v: unknown): v is SupportCategory {
  return typeof v === "string" && CATEGORY_VALUES.has(v);
}

export function supportStatusChip(status: SupportStatus): { label: string; tone: ChipTone } {
  switch (status) {
    case "in_progress":
      return { label: "In progress", tone: "brand" };
    case "resolved":
      return { label: "Resolved", tone: "paid" };
    case "closed":
      return { label: "Closed", tone: "muted" };
    default:
      return { label: "Open", tone: "accent" };
  }
}

/** Club-local "14:05" for today, otherwise the date. */
export function activityLabel(iso: string | null | undefined): string {
  if (!iso) return "—";
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "—";
  return clubTodayISO(at) === clubTodayISO() ? formatClubClock(at) ?? dateLabel(iso) : dateLabel(iso);
}

/** Date and club-local time of a message. */
export function messageTimeLabel(iso: string | null | undefined): string {
  if (!iso) return "";
  const clock = formatClubClock(iso);
  return clock ? `${activityLabel(iso)}${activityLabel(iso) === clock ? "" : ` · ${clock}`}` : "";
}

export function supportRequestRoute(id: string): string {
  return `/player/support-request?id=${encodeURIComponent(id)}`;
}

const str = (v: unknown): string => (typeof v === "string" ? v : v == null ? "" : String(v));
const strOrNull = (v: unknown): string | null => (typeof v === "string" && v ? v : typeof v === "number" ? String(v) : null);
const numOrNull = (v: unknown): number | null => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
};
const obj = (v: unknown): Record<string, unknown> | null =>
  v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null;

function toBooking(raw: unknown): SupportBookingSummary | null {
  const b = obj(raw);
  if (!b || !b.id) return null;
  return {
    id: str(b.id),
    booking_reference: strOrNull(b.booking_reference),
    tee_date: strOrNull(b.tee_date),
    tee_time: strOrNull(b.tee_time),
    total_price: numOrNull(b.total_price),
    booking_status: strOrNull(b.booking_status),
  };
}

function toPayment(raw: unknown): SupportPaymentSummary | null {
  const p = obj(raw);
  if (!p || !p.id) return null;
  return { id: str(p.id), reference: strOrNull(p.reference), amount: numOrNull(p.amount), status: strOrNull(p.status) };
}

function toMessage(raw: unknown): SupportMessage | null {
  const m = obj(raw);
  if (!m) return null;
  return {
    id: str(m.id),
    author_role: m.author_role === "staff" ? "staff" : "golfer",
    author_name: strOrNull(m.author_name),
    body: str(m.body),
    created_at: str(m.created_at),
  };
}

export function toSupportRequest(raw: unknown): SupportRequest {
  const r = obj(raw) ?? {};
  const status = str(r.status);
  const created = str(r.created_at);
  return {
    id: str(r.id),
    reference: str(r.reference),
    category: isSupportCategory(r.category) ? r.category : "other",
    subject: str(r.subject),
    message: str(r.message),
    status: STATUS_VALUES.has(status) ? (status as SupportStatus) : "open",
    booking_id: strOrNull(r.booking_id),
    payment_id: strOrNull(r.payment_id),
    booking: toBooking(r.booking),
    payment: toPayment(r.payment),
    created_at: created,
    updated_at: str(r.updated_at) || created,
    last_message_at: str(r.last_message_at) || str(r.updated_at) || created,
    resolved_at: strOrNull(r.resolved_at),
    messages: Array.isArray(r.messages)
      ? r.messages.map(toMessage).filter((m): m is SupportMessage => m != null)
      : [],
  };
}

/** Same envelope handling as the shared client: `{data: …}` or the bare payload. */
function unwrap(body: unknown): unknown {
  const o = obj(body);
  if (o && "data" in o) return o.data;
  return body;
}

function asList(payload: unknown): unknown[] {
  if (Array.isArray(payload)) return payload;
  const o = obj(payload);
  for (const key of ["items", "results", "requests"]) {
    if (o && Array.isArray(o[key])) return o[key] as unknown[];
  }
  return [];
}

export async function listSupportRequests(): Promise<SupportRequest[]> {
  const res = await client().http.get("/support/requests/");
  return asList(unwrap(res.data)).map(toSupportRequest);
}

export async function getSupportRequest(id: string): Promise<SupportRequest> {
  const res = await client().http.get(`/support/requests/${encodeURIComponent(id)}/`);
  return toSupportRequest(unwrap(res.data));
}

export async function createSupportRequest(payload: CreateSupportRequestPayload): Promise<SupportRequest> {
  const res = await client().http.post("/support/requests/", payload);
  return toSupportRequest(unwrap(res.data));
}

/** Adds a golfer message. The API returns the updated request or the new
 *  message; callers reload the request either way. */
export async function replyToSupportRequest(id: string, body: string): Promise<void> {
  await client().http.post(`/support/requests/${encodeURIComponent(id)}/messages/`, { body });
}

/** Friendly copy for the support limits, or null for other errors. */
export function supportErrorMessage(e: unknown): string | null {
  switch (serverErrorCode(e)) {
    case "support_too_many_open":
      return "You already have 5 open requests. Please wait for the club to reply to one of them, or add to an existing request.";
    case "support_rate_limited":
      return "You've sent a lot of requests today. Please try again tomorrow, or reply on one of your existing requests.";
    default:
      return null;
  }
}
