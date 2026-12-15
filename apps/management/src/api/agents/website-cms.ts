import { apiClient } from "../client";

export type WebsiteCmsStatus = { configured: boolean; updatedAt: string | null; updatedByName: string | null };

/** Whether the website CMS has a password, and when and by whom it was last reset. */
export const getWebsiteCmsStatus = async (): Promise<WebsiteCmsStatus> => {
  const response = await apiClient.get<{ data?: { configured?: boolean; updated_at?: string | null; updated_by_name?: string | null } }>(
    "/settings/website-cms/",
  );
  const data = response.data?.data ?? {};
  return { configured: Boolean(data.configured), updatedAt: data.updated_at ?? null, updatedByName: data.updated_by_name ?? null };
};

/** Set a new random CMS password. The password is in the response once and cannot be read again. */
export const resetWebsiteCmsPassword = async (): Promise<{ password: string }> => {
  const response = await apiClient.post<{ data?: { password?: string } }>("/settings/website-cms/reset/");
  const password = response.data?.data?.password;
  if (!password) throw new Error("The server did not return a password");
  return { password };
};
