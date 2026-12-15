import { apiClient } from "../client";

/*
 * Club news wire shapes: the API's own snake_case (apps/api/src/modules/
 * notification_center). Mirrors packages/schema ClubNews/RichDoc — the console
 * doesn't depend on @tyb/schema, so the types are repeated here. The API drops
 * null fields from responses, so unset optional fields are absent.
 */

export type RichMark =
  | { type: "bold" }
  | { type: "italic" }
  | { type: "link"; attrs: { href: string } };
export type RichInline =
  | { type: "text"; text: string; marks?: RichMark[] }
  | { type: "hardBreak" };
export interface RichListItem {
  type: "listItem";
  content: RichBlock[];
}
export type RichBlock =
  | { type: "paragraph"; content?: RichInline[] }
  | { type: "heading"; attrs: { level: 2 | 3 }; content?: RichInline[] }
  | { type: "bulletList"; content: RichListItem[] }
  | { type: "orderedList"; attrs?: { start?: number }; content: RichListItem[] }
  | { type: "blockquote"; content: RichBlock[] };
export interface RichDoc {
  type: "doc";
  content: RichBlock[];
}

export type ClubNewsPostType = "announcement" | "event" | "tournament" | "offer" | "course_update";
export type ClubNewsStatus = "draft" | "pending_approval" | "scheduled" | "published";
export type ClubNewsDisplayStatus = ClubNewsStatus | "expired";
export type ClubNewsCtaType = "book_tee_time" | "open_tournament" | "external_url";

export const POST_TYPES: { value: ClubNewsPostType; label: string }[] = [
  { value: "announcement", label: "Announcement" },
  { value: "event", label: "Event" },
  { value: "tournament", label: "Tournament" },
  { value: "offer", label: "Offer" },
  { value: "course_update", label: "Course update" },
];

export const DISPLAY_STATUSES: { value: ClubNewsDisplayStatus; label: string }[] = [
  { value: "draft", label: "Draft" },
  { value: "pending_approval", label: "Pending approval" },
  { value: "scheduled", label: "Scheduled" },
  { value: "published", label: "Published" },
  { value: "expired", label: "Expired" },
];

export const CTA_TYPES: { value: ClubNewsCtaType; label: string }[] = [
  { value: "book_tee_time", label: "Book a tee time" },
  { value: "open_tournament", label: "Open tournament" },
  { value: "external_url", label: "External link" },
];

export const MAX_GALLERY_IMAGES = 10;

export interface ClubNewsImage {
  url: string;
  thumb_url?: string | null;
  width?: number | null;
  height?: number | null;
  caption?: string | null;
}

export interface ClubNewsCta {
  type: ClubNewsCtaType;
  label: string;
  url?: string | null;
  tournament_id?: string | null;
}

export interface ClubNewsAttendee {
  first_name: string;
  avatar_url?: string | null;
}

export interface ClubNewsRsvpSummary {
  going_count: number;
  capacity?: number | null;
  spots_left?: number | null;
  is_going: boolean;
  is_full: boolean;
  is_open: boolean;
  attendees?: ClubNewsAttendee[];
}

export interface ClubNews {
  id: string;
  title: string;
  summary?: string | null;
  body?: string | null;
  body_doc?: RichDoc | null;
  post_type?: ClubNewsPostType;
  image_url?: string | null;
  image_thumb_url?: string | null;
  gallery?: ClubNewsImage[];
  cta?: ClubNewsCta | null;
  category?: string | null;
  is_pinned?: boolean;
  is_urgent?: boolean;
  status?: ClubNewsStatus;
  display_status?: ClubNewsDisplayStatus;
  publish_at?: string | null;
  published_at?: string | null;
  expires_at?: string | null;
  tournament_id?: string | null;
  tournament_name?: string | null;
  valid_until?: string | null;
  event_start?: string | null;
  event_end?: string | null;
  location?: string | null;
  capacity?: number | null;
  show_attendees?: boolean;
  event_cancelled_at?: string | null;
  event_cancel_reason?: string | null;
  rsvp?: ClubNewsRsvpSummary | null;
  push_sent_at?: string | null;
  approved_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

/** Writable fields (POST creates a draft, PUT is a partial update). */
export interface ClubNewsInput {
  title: string;
  summary: string | null;
  body_doc: RichDoc | null;
  post_type: ClubNewsPostType;
  image_url: string | null;
  image_thumb_url: string | null;
  gallery: ClubNewsImage[];
  cta: ClubNewsCta | null;
  tournament_id: string | null;
  valid_until: string | null;
  /** Admin only: the API rejects it from staff, so it's omitted for them. */
  is_urgent?: boolean;
  is_pinned: boolean;
  expires_at: string | null;
  event_start: string | null;
  event_end: string | null;
  location: string | null;
  capacity: number | null;
  show_attendees: boolean;
}

export interface ClubNewsAttendeeRow {
  account_id: string;
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  phone?: string | null;
  rsvp_at?: string | null;
}

export interface UploadedNewsImage {
  url: string;
  thumb_url?: string | null;
  width?: number | null;
  height?: number | null;
}

export interface ClubNewsListParams {
  post_type?: ClubNewsPostType;
  status?: ClubNewsDisplayStatus;
}

type Envelope<T> = { data: T };

const base = (id: string) => `/club-news/${encodeURIComponent(id)}`;

export const listClubNews = async (params: ClubNewsListParams = {}): Promise<ClubNews[]> => {
  const res = await apiClient.get<Envelope<ClubNews[]>>("/club-news/", {
    params: { include_drafts: true, page_size: 100, ...params },
  });
  return res.data.data ?? [];
};

export const getClubNews = async (id: string): Promise<ClubNews> => {
  const res = await apiClient.get<Envelope<ClubNews>>(`${base(id)}/`);
  return res.data.data;
};

export const createClubNews = async (payload: ClubNewsInput): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>("/club-news/", payload);
  return res.data.data;
};

export const updateClubNews = async (id: string, payload: Partial<ClubNewsInput>): Promise<ClubNews> => {
  const res = await apiClient.put<Envelope<ClubNews>>(`${base(id)}/`, payload);
  return res.data.data;
};

export const deleteClubNews = async (id: string): Promise<void> => {
  await apiClient.delete(`${base(id)}/`);
};

export const publishClubNews = async (
  id: string,
  sendPush: boolean,
): Promise<ClubNews & { recipients?: number }> => {
  const res = await apiClient.post<Envelope<ClubNews & { recipients?: number }>>(`${base(id)}/publish/`, {
    send_push: sendPush,
  });
  return res.data.data;
};

export const scheduleClubNews = async (id: string, publishAt: string): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>(`${base(id)}/schedule/`, { publish_at: publishAt });
  return res.data.data;
};

export const approveClubNews = async (id: string): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>(`${base(id)}/approve/`, {});
  return res.data.data;
};

export const unscheduleClubNews = async (id: string): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>(`${base(id)}/unschedule/`, {});
  return res.data.data;
};

export const unpublishClubNews = async (id: string): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>(`${base(id)}/unpublish/`, {});
  return res.data.data;
};

export const cancelClubNewsEvent = async (id: string, reason: string | null): Promise<ClubNews> => {
  const res = await apiClient.post<Envelope<ClubNews>>(`${base(id)}/cancel-event/`, { reason });
  return res.data.data;
};

export const listClubNewsAttendees = async (id: string): Promise<ClubNewsAttendeeRow[]> => {
  const res = await apiClient.get<Envelope<ClubNewsAttendeeRow[]>>(`${base(id)}/attendees/`);
  return res.data.data ?? [];
};

export const downloadClubNewsAttendeesCsv = async (id: string): Promise<Blob> => {
  const res = await apiClient.get<Blob>(`${base(id)}/attendees/`, {
    params: { format: "csv" },
    responseType: "blob",
    headers: { Accept: "text/csv" },
  });
  return res.data;
};

export const uploadClubNewsImage = async (
  file: File,
  onProgress?: (fraction: number) => void,
): Promise<UploadedNewsImage> => {
  const form = new FormData();
  form.append("file", file);
  const res = await apiClient.post<Envelope<UploadedNewsImage>>("/club-news/media/", form, {
    headers: { "Content-Type": "multipart/form-data" },
    onUploadProgress: (event) => {
      if (onProgress && event.total) onProgress(event.loaded / event.total);
    },
  });
  return res.data.data;
};
