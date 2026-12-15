import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  listNotificationTemplates,
  previewNotificationTemplate,
  saveNotificationTemplate,
  type NotificationTemplate,
  type TemplateVariant,
} from "@/api/agents/notification-center";

const TEMPLATES_KEY = ["management", "notification-templates"] as const;

export const useNotificationTemplates = () =>
  useQuery({ queryKey: TEMPLATES_KEY, queryFn: listNotificationTemplates });

export const useSaveNotificationTemplate = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      key,
      payload,
    }: {
      key: string;
      payload: Partial<Omit<NotificationTemplate, "key" | "is_default" | "updated_at">>;
    }) => saveNotificationTemplate(key, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: TEMPLATES_KEY }),
  });
};

export const usePreviewNotificationTemplate = () =>
  useMutation({
    mutationFn: ({ key, variants }: { key: string; variants: TemplateVariant[] }) =>
      previewNotificationTemplate(key, variants),
  });
