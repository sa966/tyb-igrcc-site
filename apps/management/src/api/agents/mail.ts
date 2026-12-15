import { apiClient } from "../client";
import { toCamelCaseDeep } from "@/lib/case";
import type {
  MailAudience,
  MailHistoryItem,
  MailHistoryResult,
  MailMessage,
  MailSendResult,
} from "../schemas/mail.schema";

const wireAudience = (audience: MailAudience) => ({
  account_types: audience.accountTypes.length ? audience.accountTypes : undefined,
  plan_ids: audience.planIds.length ? audience.planIds : undefined,
  membership_status: audience.membershipStatus && audience.membershipStatus !== "any" ? audience.membershipStatus : undefined,
});

/** Email one or more people: by account, or by plain address. */
export const sendMail = async (input: {
  accountIds?: string[];
  emails?: string[];
  message: MailMessage;
}): Promise<MailSendResult> => {
  const response = await apiClient.post<{ data?: unknown }>("/mail/send/", {
    account_ids: input.accountIds?.length ? input.accountIds : undefined,
    emails: input.emails?.length ? input.emails : undefined,
    message: input.message,
  });
  const data = toCamelCaseDeep<Partial<MailSendResult>>(response.data?.data ?? {});
  return { sent: data.sent ?? 0, failed: data.failed ?? [] };
};

/** How many accounts a broadcast would reach, without sending anything. */
export const getMailAudience = async (audience: MailAudience): Promise<{ recipients: number }> => {
  const wire = wireAudience(audience);
  const response = await apiClient.get<{ data?: { recipients?: number } }>("/mail/audience/", {
    params: {
      account_types: wire.account_types?.join(","),
      plan_ids: wire.plan_ids?.join(","),
      membership_status: wire.membership_status,
    },
  });
  return { recipients: response.data?.data?.recipients ?? 0 };
};

/** Email an audience. One-way: it can't be recalled once queued. */
export const sendMailBroadcast = async (input: {
  audience: MailAudience;
  message: MailMessage;
  name?: string;
}): Promise<{ id: string; recipients: number }> => {
  const response = await apiClient.post<{ data?: { id?: string; recipients?: number } }>("/mail/broadcast/", {
    audience: wireAudience(input.audience),
    message: input.message,
    name: input.name?.trim() || undefined,
  });
  return { id: response.data?.data?.id ?? "", recipients: response.data?.data?.recipients ?? 0 };
};

export const getMailHistory = async (params: { page: number; pageSize: number }): Promise<MailHistoryResult> => {
  const response = await apiClient.get<{ data?: unknown; meta?: { page?: number; page_size?: number; total?: number } }>(
    "/mail/history/",
    { params: { page: params.page, page_size: params.pageSize } },
  );
  const items = toCamelCaseDeep<MailHistoryItem[]>(response.data?.data ?? []);
  const meta = response.data?.meta;
  return {
    items,
    page: meta?.page ?? params.page,
    pageSize: meta?.page_size ?? params.pageSize,
    total: meta?.total ?? items.length,
  };
};
