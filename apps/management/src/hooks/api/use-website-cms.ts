import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getWebsiteCmsStatus, resetWebsiteCmsPassword } from "@/api/agents/website-cms";

const KEY = ["management", "website-cms"] as const;

export const useWebsiteCmsStatus = (enabled = true) =>
  useQuery({ queryKey: KEY, queryFn: getWebsiteCmsStatus, enabled, retry: 1 });

export const useResetWebsiteCmsPassword = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: resetWebsiteCmsPassword,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
};
