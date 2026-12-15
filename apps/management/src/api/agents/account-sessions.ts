import { z } from "zod";

import { apiClient } from "../client";

const nullableString = z.string().nullable().optional();

export const accountSessionSchema = z.object({
  id: z.string(),
  status: nullableString,
  device_name: nullableString,
  device_id: nullableString,
  app_version: nullableString,
  platform: nullableString,
  user_agent: nullableString,
  ip_address: nullableString,
  created_at: nullableString,
  last_seen_at: nullableString,
  revoked_at: nullableString,
  is_active: z.boolean().nullable().optional(),
});
export type AccountSession = z.infer<typeof accountSessionSchema>;

const listResponse = z.object({ data: z.array(accountSessionSchema) });

export const getAccountSessions = async (accountId: string): Promise<AccountSession[]> => {
  const response = await apiClient.get(`/accounts/${accountId}/sessions/`);
  return listResponse.parse(response.data).data;
};

/** Sign one device out; that phone can then be used by another account. */
export const revokeAccountSession = async (accountId: string, sessionId: string): Promise<void> => {
  await apiClient.post(`/accounts/${accountId}/sessions/${sessionId}/revoke/`, {});
};
