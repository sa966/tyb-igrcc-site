import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { getSystemSettings, patchSystemSettings } from '@/api/agents/settings';

const SETTINGS_QUERY_BASE = ['management', 'settings'] as const;

const SYSTEM_SETTINGS_KEY = [...SETTINGS_QUERY_BASE, 'system'] as const;

/** Fresh system settings bundle + version, for the System Settings dialog. */
export const useSystemSettings = (enabled: boolean) =>
  useQuery({
    queryKey: SYSTEM_SETTINGS_KEY,
    queryFn: getSystemSettings,
    enabled,
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: false,
  });

export const usePatchSystemSettings = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: patchSystemSettings,
    onSuccess: (snapshot) => {
      queryClient.setQueryData(SYSTEM_SETTINGS_KEY, snapshot);
      // Refresh other settings reads, but not the snapshot just written.
      void queryClient.invalidateQueries({
        queryKey: SETTINGS_QUERY_BASE,
        predicate: (query) => query.queryKey[2] !== 'system',
      });
    },
  });
};
