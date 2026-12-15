import { usePathname } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import {
  createRole,
  deleteRole,
  getAccessResources,
  getAccountRole,
  getMyAccess,
  getRoles,
  setAccountRole,
  updateRole,
  type RoleInput,
} from "@/api/agents/access";
import { resourceForPath } from "@/lib/roles";

const KEY = ["management", "access"] as const;
const subscribeToHydration = () => () => {};
const isClient = () => true;
const isServer = () => false;

/** The signed-in user's permissions, from the API (null until loaded). */
export const useMyAccess = (enabled = true) =>
  useQuery({ queryKey: [...KEY, "me"], queryFn: getMyAccess, enabled, staleTime: 60_000 });

export const useAccessResources = () => useQuery({ queryKey: [...KEY, "resources"], queryFn: getAccessResources });

export const useRoles = (enabled = true) => useQuery({ queryKey: [...KEY, "roles"], queryFn: getRoles, enabled });

const useInvalidate = () => {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: KEY });
};

export const useSaveRole = () => {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, input }: { id?: string; input: RoleInput }) => (id ? updateRole(id, input) : createRole(input)),
    onSuccess: () => invalidate(),
  });
};

export const useDeleteRole = () => {
  const invalidate = useInvalidate();
  return useMutation({ mutationFn: deleteRole, onSuccess: () => invalidate() });
};

export const useAccountRole = (accountId: string, enabled = true) =>
  useQuery({ queryKey: [...KEY, "account", accountId], queryFn: () => getAccountRole(accountId), enabled: enabled && Boolean(accountId) });

export const useSetAccountRole = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ accountId, roleId }: { accountId: string; roleId: string | null }) => setAccountRole(accountId, roleId),
    onSuccess: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: KEY }),
      queryClient.invalidateQueries({ queryKey: ["management", "accounts"] }),
    ]),
  });
};

/** Whether the user may change things (not just view). With no argument,
 *  the current page's resource; with several, any of them (as the API does).
 *  False until permissions load, so edit controls never flash for viewers. */
export function useCanManage(resources?: string | readonly string[]): boolean {
  const hydrated = useSyncExternalStore(subscribeToHydration, isClient, isServer);
  const pathname = usePathname() ?? "";
  const { data: access } = useMyAccess();
  if (!hydrated || !access) return false;
  if (access.is_admin) return true;
  const keys = resources ? (typeof resources === "string" ? [resources] : resources) : [resourceForPath(access, pathname)];
  return keys.some((key) => Boolean(key) && access.permissions[key as string] === "manage");
}
