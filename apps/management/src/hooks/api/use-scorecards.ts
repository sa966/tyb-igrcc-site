import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  CreateScorecardRequest,
  ListScorecardsParams,
  Scorecard,
  UpdateScorecardRequest,
} from "@/api/schemas/scorecards.schema";
import {
  createScorecard,
  deleteScorecard,
  getScorecard,
  listScorecards,
  updateScorecard,
} from "@/api/agents/scorecards";

const SCORECARDS_QUERY_KEY = ["management", "scorecards"] as const;

export const useScorecards = (params?: ListScorecardsParams) => {
  const serialized = params ? JSON.stringify(params) : "default";
  return useQuery({
    queryKey: [...SCORECARDS_QUERY_KEY, serialized],
    queryFn: () => listScorecards(params),
  });
};

export const useScorecard = (scorecardId?: string) =>
  useQuery<Scorecard>({
    queryKey: [...SCORECARDS_QUERY_KEY, "detail", scorecardId ?? "none"],
    queryFn: () => getScorecard(scorecardId ?? ""),
    enabled: Boolean(scorecardId),
  });

export const useCreateScorecard = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateScorecardRequest) => createScorecard(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: SCORECARDS_QUERY_KEY });
    },
  });
};

export const useUpdateScorecard = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ scorecardId, payload }: { scorecardId: string; payload: UpdateScorecardRequest }) =>
      updateScorecard(scorecardId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: SCORECARDS_QUERY_KEY }),
        queryClient.invalidateQueries({ queryKey: [...SCORECARDS_QUERY_KEY, "detail", variables.scorecardId] }),
      ]);
    },
  });
};

export const useDeleteScorecard = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scorecardId: string) => deleteScorecard(scorecardId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: SCORECARDS_QUERY_KEY });
    },
  });
};
