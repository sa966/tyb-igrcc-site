import { apiClient } from "../client";

/* Wire shapes are the API's own snake_case (see apps/api/src/modules/notification_center). */

export type NotificationCategory =
  | "bookings"
  | "rounds"
  | "tournaments"
  | "club_news"
  | "achievements"
  | "account";

export const NOTIFICATION_CATEGORIES: { key: NotificationCategory; label: string }[] = [
  { key: "bookings", label: "Bookings & tee times" },
  { key: "rounds", label: "Rounds & scores" },
  { key: "tournaments", label: "Tournaments" },
  { key: "club_news", label: "Club news" },
  { key: "achievements", label: "Achievements" },
  { key: "account", label: "Account & payments" },
];

export const TEMPLATE_TONES = [
  "friendly",
  "playful",
  "competitive",
  "motivational",
  "weekend",
  "short",
  "formal",
] as const;

export interface TemplateVariant {
  tone: string;
  title: string;
  body: string;
}

export interface NotificationTemplate {
  key: string;
  category: NotificationCategory;
  name: string;
  variants: TemplateVariant[];
  channels: { push: boolean; in_app: boolean; email: boolean };
  is_active: boolean;
  is_default: boolean;
  updated_at?: string | null;
}

export interface RenderedVariant {
  title: string;
  body: string;
  tone: string;
}

type Envelope<T> = { data: T };

export const listNotificationTemplates = async (): Promise<NotificationTemplate[]> => {
  const res = await apiClient.get<Envelope<NotificationTemplate[]>>("/notifications/templates/");
  return res.data.data ?? [];
};

export const saveNotificationTemplate = async (
  key: string,
  payload: Partial<Omit<NotificationTemplate, "key" | "is_default" | "updated_at">>,
): Promise<NotificationTemplate> => {
  const res = await apiClient.put<Envelope<NotificationTemplate>>(
    `/notifications/templates/${encodeURIComponent(key)}/`,
    payload,
  );
  return res.data.data;
};

export const previewNotificationTemplate = async (
  key: string,
  variants: TemplateVariant[],
): Promise<RenderedVariant[]> => {
  const res = await apiClient.post<Envelope<RenderedVariant[]>>(
    `/notifications/templates/${encodeURIComponent(key)}/preview/`,
    { variants },
  );
  return res.data.data ?? [];
};
