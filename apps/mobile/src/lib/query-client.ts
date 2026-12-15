import { AppState } from "react-native";
import NetInfo from "@react-native-community/netinfo";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { QueryClient, focusManager, onlineManager } from "@tanstack/react-query";
import { createAsyncStoragePersister } from "@tanstack/query-async-storage-persister";
import type { PersistQueryClientProviderProps } from "@tanstack/react-query-persist-client";

/** How long a screen's data counts as fresh. Inside this window, opening or
 *  returning to a screen shows what we have and does not hit the network. */
export const STALE_MS = {
  /** Lists that change slowly: tournaments, rounds, registrations. */
  list: 2 * 60_000,
  /** Things that move during play. */
  live: 15_000,
} as const;

const DAY = 24 * 60 * 60 * 1000;

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: STALE_MS.list,
      // Kept (and saved to disk) for a day, so a cold start or a dead signal
      // still opens on the last data instead of a spinner.
      gcTime: DAY,
      retry: 1,
      // Show cached data when offline instead of pausing on a spinner.
      networkMode: "offlineFirst",
      refetchOnReconnect: true,
      refetchOnWindowFocus: true, // "focus" = app returns to the foreground (see below)
      refetchOnMount: true, // only refetches when the data is stale
    },
  },
});

// React Native has no window focus or browser online events: feed TanStack
// from the app state and the network state.
focusManager.setEventListener((handleFocus) => {
  const sub = AppState.addEventListener("change", (state) => handleFocus(state === "active"));
  return () => sub.remove();
});
onlineManager.setEventListener((setOnline) => NetInfo.addEventListener((state) => setOnline(state.isConnected !== false)));

const persister = createAsyncStoragePersister({ storage: AsyncStorage, key: "tyb.query-cache.v1", throttleTime: 2000 });

/** Bump when a cached shape changes so old saved copies are dropped. */
const CACHE_BUSTER = "1";

export const persistOptions: PersistQueryClientProviderProps["persistOptions"] = {
  persister,
  maxAge: DAY,
  buster: CACHE_BUSTER,
  dehydrateOptions: {
    // Only finished reads go to disk; nothing in flight or failed.
    shouldDehydrateQuery: (query) => query.state.status === "success",
  },
};

let owner: string | null = null;

/** Binds the cache to the signed-in account; another account never sees it. */
export function setQueryCacheOwner(accountId: string | null) {
  if (accountId === owner) return;
  owner = accountId;
  void clearQueryCache();
}

/** Sign-out / session expiry: drop everything in memory and on disk. */
export async function clearQueryCache() {
  queryClient.clear();
  try {
    await persister.removeClient();
  } catch {
    // storage unavailable: memory is already clear
  }
}
