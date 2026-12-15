import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getMailAudience, getMailHistory, sendMail, sendMailBroadcast } from "@/api/agents/mail";
import type { MailAudience } from "@/api/schemas/mail.schema";

const MAIL_QUERY_BASE = ["management", "mail"] as const;

/** Live recipient count for the audience being built. */
export const useMailAudience = (audience: MailAudience, enabled = true) =>
  useQuery({
    queryKey: [...MAIL_QUERY_BASE, "audience", audience],
    queryFn: () => getMailAudience(audience),
    enabled,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
    retry: 1,
  });

export const useMailHistory = (params: { page: number; pageSize: number }) =>
  useQuery({
    queryKey: [...MAIL_QUERY_BASE, "history", params],
    queryFn: () => getMailHistory(params),
    placeholderData: keepPreviousData,
  });

export const useSendMail = () => useMutation({ mutationFn: sendMail });

export const useSendMailBroadcast = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: sendMailBroadcast,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...MAIL_QUERY_BASE, "history"] }),
  });
};
