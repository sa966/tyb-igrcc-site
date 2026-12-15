import { z } from "zod";

// Wire shape of GET /notifications: snake_case, like the rest of the API.
// serialize_response drops null fields, so anything nullable can be absent.
export const notificationSchema = z.object({
  id: z.string(),
  user_id: z.string().optional(),
  type: z.string().optional(),
  category: z.string().optional(),
  title: z.string().optional(),
  message: z.string().optional(),
  // The `data` JSONB column is auto-decoded server-side (see
  // src/core/database.py's jsonb type codec), so this arrives as an object.
  data: z.record(z.string(), z.unknown()).nullable().optional(),
  is_read: z.boolean().optional(),
  is_action_required: z.boolean().optional(),
  action_url: z.string().nullable().optional(),
  expires_at: z.string().nullable().optional(),
  created_at: z.string().optional(),
  updated_at: z.string().optional(),
  read_at: z.string().nullable().optional(),
});

export const notificationsResponseSchema = z.object({
  status_code: z.number(),
  message: z.string(),
  data: z.array(notificationSchema),
  meta: z
    .object({
      page: z.number().optional(),
      page_size: z.number().optional(),
      total: z.number().optional(),
      total_pages: z.number().optional(),
    })
    .optional(),
});

export type NotificationWire = z.infer<typeof notificationSchema>;
export type NotificationsResponse = z.infer<typeof notificationsResponseSchema>;

export type Notification = {
  id: string;
  userId?: string;
  type: string;
  category?: string;
  title: string;
  message: string;
  data: Record<string, unknown> | null;
  isRead: boolean;
  isActionRequired: boolean;
  actionUrl: string | null;
  expiresAt: string | null;
  createdAt: string | null;
  readAt: string | null;
};

export const toNotification = (wire: NotificationWire): Notification => ({
  id: wire.id,
  userId: wire.user_id,
  type: wire.type ?? "",
  category: wire.category,
  title: wire.title ?? "",
  message: wire.message ?? "",
  data: wire.data ?? null,
  isRead: wire.is_read ?? false,
  isActionRequired: wire.is_action_required ?? false,
  actionUrl: wire.action_url ?? null,
  expiresAt: wire.expires_at ?? null,
  createdAt: wire.created_at ?? null,
  readAt: wire.read_at ?? null,
});
