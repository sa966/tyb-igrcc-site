import { useCallback, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";

import { getAccountProfile } from "@/api/agents/accounts";
import { getAccount as getStoredAccount, setAccount as persistAccount } from "@/api/client";
import type { AuthAccount } from "@/api/schemas/auth.schema";
import { mergeAccountDetails } from "@/lib/account";

type UseMeResult = {
  account: AuthAccount | null;
  isAuthenticated: boolean;
  fullName: string | null;
  initials: string | null;
  refresh: () => void;
};

export function useMe(): UseMeResult {
  const cachedAccount = useMemo(() => getStoredAccount<AuthAccount>(), []);

  const { data: account, refetch } = useQuery({
    queryKey: ["account", "me"],
    // The session cookie is HttpOnly; the cached account says we signed in.
    enabled: Boolean(cachedAccount),
    initialData: cachedAccount ?? undefined,
    staleTime: 5 * 60 * 1000,
    retry: 1,
    queryFn: async () => {
      const storedAccount = getStoredAccount<AuthAccount>();

      try {
        const profileResponse = await getAccountProfile();
        const mergedAccount = mergeAccountDetails(storedAccount, profileResponse.data);
        persistAccount(mergedAccount);
        return mergedAccount;
      } catch (error) {
        console.error("[Auth] Failed to refresh current account", error);
        if (!storedAccount) {
          persistAccount(null);
        }
        return storedAccount ?? null;
      }
    },
  });

  const fullName = useMemo(() => composeFullName(account), [account]);
  const initials = useMemo(() => composeInitials(account), [account]);

  const refresh = useCallback(() => {
    void refetch();
  }, [refetch]);

  return {
    account: account ?? null,
    isAuthenticated: Boolean(account),
    fullName,
    initials,
    refresh,
  };
}

function composeFullName(user: AuthAccount | null | undefined): string | null {
  if (!user) return null;

  const parts = [user.firstName, user.lastName].filter(Boolean);
  if (parts.length === 0) {
    return user.username ?? null;
  }

  return parts.join(" ");
}

function composeInitials(user: AuthAccount | null | undefined): string | null {
  if (!user) return null;

  const candidates = [user.firstName, user.lastName].filter(Boolean);
  if (candidates.length === 0 && user.username) {
    return user.username
      .toUpperCase()
      .split("")
      .slice(0, 2)
      .join("");
  }

  return (
    candidates
      .map((value) => value?.[0]?.toUpperCase() ?? "")
      .join("")
      .slice(0, 2) || null
  );
}


