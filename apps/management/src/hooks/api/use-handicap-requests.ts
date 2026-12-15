import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  approveHandicapRequest,
  getHandicapRequests,
  rejectHandicapRequest,
  type HandicapRequest,
  type HandicapRequestStatus,
} from "@/api/agents/handicap-requests";

const QUERY_BASE = ["management", "handicap-requests"] as const;

export const useHandicapRequests = (status?: HandicapRequestStatus) =>
  useQuery({
    queryKey: [...QUERY_BASE, status ?? "all"],
    queryFn: () => getHandicapRequests(status),
  });

export const useReviewHandicapRequest = () => {
  const queryClient = useQueryClient();
  return useMutation<HandicapRequest, Error, { id: string; approve: boolean; note?: string }>({
    mutationFn: ({ id, approve, note }) =>
      approve ? approveHandicapRequest(id, note) : rejectHandicapRequest(id, note ?? ""),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: QUERY_BASE }),
        // Approving changes the player's handicap on account views.
        queryClient.invalidateQueries({ queryKey: ["management", "accounts"] }),
      ]);
    },
  });
};
