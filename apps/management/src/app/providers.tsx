'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { ACCOUNT_SESSION_CHANGED } from '@/api/client';
import { Toaster } from '@/components/ui/toast';
import { useEffect, useState } from 'react';

export function QueryProvider({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000, // 1 minute
            refetchOnWindowFocus: false,
            retry: 1,
          },
          mutations: {
            // Mutations are not idempotent (payments, broadcasts, deletes):
            // never replay one automatically after a failure.
            retry: 0,
          },
        },
      })
  );

  useEffect(() => {
    try {
      window.localStorage.removeItem('tyb-admin-query-cache');
    } catch {
      // Storage can be unavailable under browser privacy settings.
    }
    const sessionChannel = typeof BroadcastChannel === 'undefined'
      ? null
      : new BroadcastChannel(ACCOUNT_SESSION_CHANGED);
    const clearCache = () => {
      queryClient.clear();
      sessionChannel?.postMessage(null);
    };
    if (sessionChannel) {
      sessionChannel.onmessage = () => {
        queryClient.clear();
        window.location.reload();
      };
    }
    window.addEventListener(ACCOUNT_SESSION_CHANGED, clearCache);
    return () => {
      window.removeEventListener(ACCOUNT_SESSION_CHANGED, clearCache);
      sessionChannel?.close();
    };
  }, [queryClient]);

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      <Toaster />
      {process.env.NODE_ENV === 'development' && <ReactQueryDevtools initialIsOpen={false} />}
    </QueryClientProvider>
  );
}

