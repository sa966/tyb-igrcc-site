import { apiClient } from "../client";
import {
  notificationsResponseSchema,
  toNotification,
  type Notification,
  type NotificationsResponse,
} from "../schemas/notification.schema";

type ParsedNotification = Notification & {
  payload: Record<string, unknown> | null;
};

// The backend's `data` JSONB column is auto-decoded server-side, so this is
// already an object by the time it reaches us -- no JSON.parse needed. Kept
// as a passthrough (rather than inlining `notification.data` directly)
// so a future reshape only needs to change this one function.
const parsePayload = (
  value?: Record<string, unknown> | null,
): Record<string, unknown> | null => value ?? null;

export const getNotifications = async (): Promise<{
  notifications: ParsedNotification[];
  meta: NotificationsResponse["meta"];
  statusCode: number;
  message: string;
}> => {
  const response = await apiClient.get<NotificationsResponse>("/notifications");
  const validated = notificationsResponseSchema.parse(response.data);

  const notifications = validated.data.map<ParsedNotification>((wire) => {
    const notification = toNotification(wire);
    return { ...notification, payload: parsePayload(notification.data) };
  });

  return {
    notifications,
    meta: validated.meta,
    statusCode: validated.status_code,
    message: validated.message,
  };
};

export type { ParsedNotification };


