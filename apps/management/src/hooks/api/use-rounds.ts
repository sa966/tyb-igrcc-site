import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addRoundParticipants,
  addRoundScores,
  completeRound,
  createRound,
  getRound,
  getRoundParticipants,
  getRoundScorecard,
  getRoundScoreEvents,
  getRoundScores,
  getRounds as getManagementRounds,
  getStarterParticipants,
  removeRoundParticipant,
  updateRound,
  validateStarterParticipant,
  type RoundsListResult,
} from "@/api/agents/rounds";
import type {
  AddRoundParticipantsRequest,
  AddRoundScoresRequest,
  CreateRoundRequest,
  GetRoundsParams,
  Round,
  RoundParticipant,
  RoundScore,
  RoundScoreEvent,
  RoundScorecard,
  GetRoundScoreEventsParams,
  UpdateRoundRequest,
  StarterParticipant,
  GetStarterParticipantsParams,
  ValidateStarterParticipantRequest,
} from "@/api/schemas/rounds.schema";

type UseManagementRoundsOptions = {
  enabled?: boolean;
  staleTime?: number;
  refetchInterval?: number | false;
};

type UseRoundQueryOptions = {
  enabled?: boolean;
  staleTime?: number;
  refetchInterval?: number | false;
};

const MANAGEMENT_ROUNDS_KEY = ["management", "rounds"] as const;

export const useManagementRounds = (params?: GetRoundsParams, options?: UseManagementRoundsOptions) => {
  const serialized = params ? JSON.stringify(params) : "default";
  return useQuery<RoundsListResult>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, serialized],
    queryFn: () => getManagementRounds(params),
    enabled: options?.enabled ?? true,
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });
};

export const useRound = (roundId?: string, options?: UseRoundQueryOptions) =>
  useQuery<Round | null>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", roundId ?? "none"],
    queryFn: () => getRound(roundId ?? ""),
    enabled: (options?.enabled ?? true) && Boolean(roundId),
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });

export const useCreateRound = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateRoundRequest) => createRound(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: MANAGEMENT_ROUNDS_KEY });
    },
  });
};

export const useUpdateRound = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ roundId, payload }: { roundId: string; payload: UpdateRoundRequest }) =>
      updateRound(roundId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: MANAGEMENT_ROUNDS_KEY }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", variables.roundId] }),
      ]);
    },
  });
};

export const useRoundParticipants = (roundId?: string, options?: UseRoundQueryOptions) =>
  useQuery<RoundParticipant[]>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "participants", roundId ?? "none"],
    queryFn: () => getRoundParticipants(roundId ?? ""),
    enabled: (options?.enabled ?? true) && Boolean(roundId),
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });

export const useAddRoundParticipants = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      roundId,
      payload,
    }: {
      roundId: string;
      payload: AddRoundParticipantsRequest;
    }) => addRoundParticipants(roundId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "participants", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "scores", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "score-events", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["round", "standings", variables.roundId],
        }),
      ]);
    },
  });
};

export const useRemoveRoundParticipant = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      roundId,
      participantId,
      accountId,
    }: {
      roundId: string;
      participantId: string;
      accountId?: string | null;
    }) => removeRoundParticipant(roundId, participantId, accountId),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "participants", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "scores", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "score-events", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["round", "standings", variables.roundId],
        }),
      ]);
    },
  });
};

export const useRoundScores = (roundId?: string, options?: UseRoundQueryOptions) =>
  useQuery<RoundScore[]>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "scores", roundId ?? "none"],
    queryFn: () => getRoundScores(roundId ?? ""),
    enabled: (options?.enabled ?? true) && Boolean(roundId),
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });

export const useRoundScoreEvents = (
  roundId?: string,
  params?: GetRoundScoreEventsParams,
  options?: UseRoundQueryOptions,
) => {
  const serialized = params ? JSON.stringify(params) : "default";

  return useQuery<RoundScoreEvent[]>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "score-events", roundId ?? "none", serialized],
    queryFn: () => getRoundScoreEvents(roundId ?? "", params),
    enabled: (options?.enabled ?? true) && Boolean(roundId),
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });
};

export const useAddRoundScores = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ roundId, payload }: { roundId: string; payload: AddRoundScoresRequest }) =>
      addRoundScores(roundId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "scores", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...MANAGEMENT_ROUNDS_KEY, "scorecard", variables.roundId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["round", "standings", variables.roundId],
        }),
      ]);
    },
  });
};

export const useRoundScorecard = (roundId?: string, options?: UseRoundQueryOptions) =>
  useQuery<RoundScorecard | null>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "scorecard", roundId ?? "none"],
    queryFn: () => getRoundScorecard(roundId ?? ""),
    enabled: (options?.enabled ?? true) && Boolean(roundId),
    staleTime: options?.staleTime,
    refetchInterval: options?.refetchInterval,
  });

export const useCompleteRound = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (roundId: string) => completeRound(roundId),
    onSuccess: async (_data, roundId) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: MANAGEMENT_ROUNDS_KEY }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "detail", roundId] }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "participants", roundId] }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "scores", roundId] }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "score-events", roundId] }),
        queryClient.invalidateQueries({ queryKey: [...MANAGEMENT_ROUNDS_KEY, "scorecard", roundId] }),
        queryClient.invalidateQueries({ queryKey: ["round", "standings", roundId] }),
      ]);
    },
  });
};

export const useStarterParticipants = (
  roundId?: string,
  params?: GetStarterParticipantsParams,
) =>
  useQuery<StarterParticipant[]>({
    queryKey: [...MANAGEMENT_ROUNDS_KEY, "starter-participants", roundId ?? "none", JSON.stringify(params ?? {})],
    queryFn: async () => {
      if (!roundId) return [];
      const response = await getStarterParticipants(roundId, params);
      return response.data ?? response.participants ?? [];
    },
    enabled: Boolean(roundId),
  });

export const useValidateStarterParticipant = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      roundId,
      accountId,
      payload,
    }: {
      roundId: string;
      accountId: string;
      payload: ValidateStarterParticipantRequest;
    }) => validateStarterParticipant(roundId, accountId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: [...MANAGEMENT_ROUNDS_KEY, "starter-participants"],
      });
    },
  });
};
