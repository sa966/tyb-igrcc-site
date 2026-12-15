import { useCallback, useEffect, useState } from "react";

import { getNotifications, type ParsedNotification } from "@/api/agents/notifications";
import type { NotificationsResponse } from "@/api/schemas/notification.schema";

type NotificationsMeta = NotificationsResponse["meta"];

type UseNotificationsResult = {
  notifications: ParsedNotification[];
  isLoading: boolean;
  error: string | null;
  meta: NotificationsMeta;
  refresh: () => Promise<void>;
};

const initialState: ParsedNotification[] = [];

export function useNotifications(): UseNotificationsResult {
  const [notifications, setNotifications] = useState<ParsedNotification[]>(initialState);
  const [meta, setMeta] = useState<NotificationsMeta>(undefined);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchNotifications = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const { notifications: data, meta: metaData } = await getNotifications();
      setNotifications(data);
      setMeta(metaData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load notifications");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchNotifications();
  }, [fetchNotifications]);

  return {
    notifications,
    isLoading,
    error,
    meta,
    refresh: fetchNotifications,
  };
}



