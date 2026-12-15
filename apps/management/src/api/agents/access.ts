import { z } from "zod";

import { apiClient } from "../client";

export const ACCESS_LEVELS = ["view", "manage"] as const;
export type AccessLevel = (typeof ACCESS_LEVELS)[number];

const levelSchema = z.enum(ACCESS_LEVELS);

export const accessResourceSchema = z.object({
  key: z.string(),
  label: z.string(),
  path: z.string().nullable(),
});
export type AccessResource = z.infer<typeof accessResourceSchema>;

export const myAccessSchema = z.object({
  account_type: z.string().nullable().optional(),
  role_id: z.string().nullable().optional(),
  role_name: z.string().nullable().optional(),
  is_admin: z.boolean(),
  permissions: z.record(z.string(), levelSchema),
  resources: z.array(accessResourceSchema),
});
export type MyAccess = z.infer<typeof myAccessSchema>;

export const roleSchema = z.object({
  id: z.string(),
  key: z.string(),
  name: z.string(),
  description: z.string().nullable().optional(),
  is_system: z.boolean(),
  permissions: z.record(z.string(), levelSchema),
  account_count: z.coerce.number(),
});
export type Role = z.infer<typeof roleSchema>;

export type RoleInput = {
  name: string;
  description?: string | null;
  permissions: Record<string, AccessLevel | "none">;
};

/** What the signed-in user may open; decided by the API. */
export const getMyAccess = async (): Promise<MyAccess> => {
  const response = await apiClient.get("/access/me/");
  return z.object({ data: myAccessSchema }).parse(response.data).data;
};

export const getAccessResources = async (): Promise<AccessResource[]> => {
  const response = await apiClient.get("/access/resources/");
  return z.object({ data: z.array(accessResourceSchema) }).parse(response.data).data;
};

export const getRoles = async (): Promise<Role[]> => {
  const response = await apiClient.get("/access/roles/");
  return z.object({ data: z.array(roleSchema) }).parse(response.data).data;
};

export const createRole = async (input: RoleInput): Promise<Role> => {
  const response = await apiClient.post("/access/roles/", input);
  return z.object({ data: roleSchema }).parse(response.data).data;
};

export const updateRole = async (id: string, input: RoleInput): Promise<Role> => {
  const response = await apiClient.put(`/access/roles/${id}/`, input);
  return z.object({ data: roleSchema }).parse(response.data).data;
};

export const deleteRole = async (id: string): Promise<void> => {
  await apiClient.delete(`/access/roles/${id}/`);
};

/** null = the built-in role for the account's type. */
export const setAccountRole = async (accountId: string, roleId: string | null): Promise<void> => {
  await apiClient.put(`/access/accounts/${accountId}/role/`, { role_id: roleId });
};

export const accountRoleSchema = z.object({
  role_id: z.string().nullable(),
  effective_role_name: z.string().nullable().optional(),
  account_type: z.string().nullable().optional(),
});
export type AccountRole = z.infer<typeof accountRoleSchema>;

export const getAccountRole = async (accountId: string): Promise<AccountRole> => {
  const response = await apiClient.get(`/access/accounts/${accountId}/role/`);
  return z.object({ data: accountRoleSchema }).parse(response.data).data;
};
