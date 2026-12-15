import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import type { HandicapSwitches } from '@/api/agents/tournament';
import {
  getMissingScores,
  removePlayerScore,
  resetTournamentScoreboard,
  getHandicapConfig,
  updateHandicapConfig,
  uploadHandicapChart,
  addTournamentParticipants,
  addMembersToTeam,
  confirmTournamentPayment,
  createTournament,
  createTournamentRound,
  createTournamentTeams,
  deleteTournament,
  getAccountTournamentRegistrations,
  getTournament,
  getTournamentLeaderboard,
  getTournamentRegistrations,
  getTournamentRounds,
  getTournamentScoreboard,
  getTournamentScoreEvents,
  getTournamentScoringDashboard,
  getTournamentTeams,
  getTournaments,
  getMyTournamentScoringPermissions,
  notifyTournamentRegistrants,
  removeMembersFromTeam,
  submitTournamentRoundScores,
  submitTournamentScoreEntry,
  type TournamentsListResult,
  updateRegistrationStatus,
  removeRegistration,
  updateRegistrationRoles,
  setRegistrationPlayingHandicap,
  updateRegistrationDetails,
  type RegistrationDetailsUpdate,
  updateRegistrationScoringPermissions,
  updateTournament,
} from '@/api/agents/tournament';
import type {
  AddMembersToTeamRequest,
  AddTournamentParticipantsRequest,
  ConfirmTournamentPaymentRequest,
  CreateTournamentRequest,
  CreateTournamentResponse,
  CreateTournamentRoundRequest,
  CreateTournamentTeamsRequest,
  GetTournamentLeaderboardParams,
  GetTournamentLeaderboardResponse,
  GetTournamentRegistrationsResponse,
  GetTournamentResponse,
  GetTournamentRoundsResponse,
  GetTournamentTeamsResponse,
  GetTournamentsParams,
  LeaderboardEntry,
  ScoreEvent,
  ScoreEventParams,
  ScoringScope,
  SubmitTournamentScoresRequest,
  TournamentRegistration,
  TournamentRound,
  TournamentScoreboardRow,
  TournamentTeam,
  UpdateScoringPermissionsRequest,
  UpdateRegistrationStatusRequest,
  UpdateTournamentRequest,
} from '@/api/schemas/tournament.schema';

const TOURNAMENTS_QUERY_BASE = ['management', 'tournaments'] as const;

export const useTournaments = (params?: GetTournamentsParams) => {
  const serialized = params ? JSON.stringify(params) : 'all';

  return useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, serialized],
    queryFn: () => getTournaments(params),
    select: (result: TournamentsListResult) => result,
  });
};

export const useAccountTournamentRegistrations = (accountId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'account', accountId],
    queryFn: () => getAccountTournamentRegistrations(accountId ?? ''),
    enabled: Boolean(accountId),
  });

export const useTournament = (id?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'detail', id],
    queryFn: () => getTournament(id ?? ''),
    enabled: Boolean(id),
    select: (response: GetTournamentResponse) => response.data ?? null,
  });

export const useTournamentRegistrations = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations', tournamentId],
    queryFn: () => getTournamentRegistrations(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response: GetTournamentRegistrationsResponse) =>
      response.registrations ?? response.data ?? ([] as TournamentRegistration[]),
  });

export const useTournamentScoreboard = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoreboard', tournamentId],
    queryFn: () => getTournamentScoreboard(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response) => {
      const data = response.data;
      const nestedEntries = Array.isArray(data) ? data : data?.entries;
      return (
        response.scoreboard ??
        response.rows ??
        response.entries ??
        nestedEntries ??
        ([] as TournamentScoreboardRow[])
      );
    },
  });

export const useTournamentScoreEvents = (tournamentId?: string, params?: ScoreEventParams) => {
  const serialized = params ? JSON.stringify(params) : 'default';

  return useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'score-events', tournamentId, serialized],
    queryFn: () => getTournamentScoreEvents(tournamentId ?? '', params),
    enabled: Boolean(tournamentId),
    select: (response) =>
      response.scoreEvents ??
      response.score_events ??
      response.events ??
      response.data ??
      ([] as ScoreEvent[]),
  });
};

export const useTournamentScoringDashboard = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', tournamentId],
    queryFn: () => getTournamentScoringDashboard(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response) => response.data ?? response,
  });

export const useMyTournamentScoringPermissions = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'my-scoring-permissions', tournamentId],
    queryFn: () => getMyTournamentScoringPermissions(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response) =>
      response.permissions ?? response.scopes ?? response.data ?? ([] as ScoringScope[]),
  });

export const useTournamentTeams = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'teams', tournamentId],
    queryFn: () => getTournamentTeams(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response: GetTournamentTeamsResponse) =>
      response.teams ?? response.data ?? ([] as TournamentTeam[]),
  });

export const useTournamentRounds = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'rounds', tournamentId],
    queryFn: () => getTournamentRounds(tournamentId ?? ''),
    enabled: Boolean(tournamentId),
    select: (response: GetTournamentRoundsResponse) =>
      response.rounds ?? response.data ?? ([] as TournamentRound[]),
  });

export const useTournamentLeaderboard = (tournamentId?: string, params?: GetTournamentLeaderboardParams) => {
  const serialized = params ? JSON.stringify(params) : 'default';

  return useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'leaderboard', tournamentId, serialized],
    queryFn: () => getTournamentLeaderboard(tournamentId ?? '', params),
    enabled: Boolean(tournamentId),
    select: (response: GetTournamentLeaderboardResponse) =>
      response.leaderboard ?? response.data ?? ([] as LeaderboardEntry[]),
  });
};

export const useCreateTournament = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateTournamentRequest) => createTournament(payload),
    onSuccess: async (result: CreateTournamentResponse) => {
      await queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE });
      if (result.data?.id) {
        await queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'detail', result.data.id],
        });
      }
    },
  });
};

export const useUpdateTournament = (id: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateTournamentRequest) => updateTournament(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'detail', id] }),
      ]);
    },
  });
};

export const useUpdateRegistrationStatus = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      registrationId,
      payload,
    }: {
      registrationId: string;
      payload: UpdateRegistrationStatusRequest;
      tournamentId?: string;
    }) => updateRegistrationStatus(registrationId, payload),
    onSuccess: async (_result, variables) => {
      await queryClient.invalidateQueries({
        queryKey: [
          ...TOURNAMENTS_QUERY_BASE,
          'registrations',
          variables.tournamentId,
        ],
      });
    },
  });
};

/** Invalidates the registrations list (and the leaderboard that depends on it). */
export function useRegistrationsRefresh() {
  const queryClient = useQueryClient();
  return async (tournamentId?: string) => {
    await queryClient.invalidateQueries({
      queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations', tournamentId],
    });
    await queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE });
  };
}

export const useRemoveRegistration = () => {
  const refresh = useRegistrationsRefresh();
  return useMutation({
    mutationFn: ({ registrationId, force }: { registrationId: string; force?: boolean; tournamentId?: string }) =>
      removeRegistration(registrationId, force),
    onSuccess: (_r, v) => refresh(v.tournamentId),
  });
};

export const useUpdateRegistrationRoles = () => {
  const refresh = useRegistrationsRefresh();
  return useMutation({
    mutationFn: ({ registrationId, roles }: { registrationId: string; roles: string[]; tournamentId?: string }) =>
      updateRegistrationRoles(registrationId, roles),
    onSuccess: (_r, v) => refresh(v.tournamentId),
  });
};

export const useSetRegistrationPlayingHandicap = () => {
  const refresh = useRegistrationsRefresh();
  return useMutation({
    mutationFn: ({
      registrationId,
      playingHandicap,
    }: {
      registrationId: string;
      playingHandicap: number | null;
      tournamentId?: string;
    }) => setRegistrationPlayingHandicap(registrationId, playingHandicap),
    onSuccess: (_r, v) => refresh(v.tournamentId),
  });
};

export const useUpdateRegistrationDetails = () => {
  const refresh = useRegistrationsRefresh();
  return useMutation({
    mutationFn: ({
      registrationId,
      payload,
    }: {
      registrationId: string;
      payload: RegistrationDetailsUpdate;
      tournamentId?: string;
    }) => updateRegistrationDetails(registrationId, payload),
    onSuccess: (_r, v) => refresh(v.tournamentId),
  });
};

export const useAddTournamentParticipants = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      tournamentId,
      payload,
    }: {
      tournamentId: string;
      payload: AddTournamentParticipantsRequest;
    }) => addTournamentParticipants(tournamentId, payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE }),
        queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations', variables.tournamentId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', variables.tournamentId],
        }),
      ]);
    },
  });
};

export const useNotifyTournamentRegistrants = () => {
  return useMutation({
    mutationFn: ({
      tournamentId,
      sendEmail = false,
    }: {
      tournamentId: string;
      sendEmail?: boolean;
    }) => notifyTournamentRegistrants(tournamentId, sendEmail),
  });
};

export const useUpdateRegistrationScoringPermissions = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      registrationId,
      payload,
    }: {
      registrationId: string;
      payload: UpdateScoringPermissionsRequest;
      tournamentId?: string;
    }) => updateRegistrationScoringPermissions(registrationId, payload),
    onSuccess: async (result, variables) => {
      const updatedScopes =
        result.scopes ??
        result.registration?.scoringScopes ??
        result.registration?.scoring_scopes ??
        // Some backends return `{ data: { registrationId, accountId, scopes } }`
        (result.data && typeof result.data === 'object' && 'scopes' in result.data
          ? (result.data as { scopes?: TournamentRegistration['scoringScopes'] }).scopes
          : undefined);

      if (updatedScopes?.length) {
        const registrationsKey = variables.tournamentId
          ? [...TOURNAMENTS_QUERY_BASE, 'registrations', variables.tournamentId]
          : [...TOURNAMENTS_QUERY_BASE, 'registrations'];

        queryClient.setQueryData(registrationsKey, (current?: TournamentRegistration[]) => {
          if (!Array.isArray(current)) return current;
          return current.map((registration) => {
            if (registration.id !== variables.registrationId) return registration;
            return {
              ...registration,
              scoringScopes: updatedScopes,
              scoring_scopes: updatedScopes,
            };
          });
        });
      }

      if (!variables.tournamentId) {
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations'] }),
          queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard'] }),
          queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'my-scoring-permissions'] }),
        ]);
        return;
      }

      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations', variables.tournamentId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', variables.tournamentId],
        }),
        queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'my-scoring-permissions', variables.tournamentId],
        }),
      ]);
    },
  });
};

export const useCreateTournamentTeams = (tournamentId: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateTournamentTeamsRequest) =>
      createTournamentTeams(tournamentId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'teams', tournamentId] });
    },
  });
};

export const useAddMembersToTeam = (tournamentId: string, teamId: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: AddMembersToTeamRequest) => addMembersToTeam(tournamentId, teamId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'teams', tournamentId] });
    },
  });
};

export const useRemoveMembersFromTeam = (tournamentId: string, teamId: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (members: string[]) => removeMembersFromTeam(tournamentId, teamId, { members }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'teams', tournamentId] });
    },
  });
};

export const useCreateTournamentRound = (tournamentId: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateTournamentRoundRequest) =>
      createTournamentRound(tournamentId, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'rounds', tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', tournamentId] }),
      ]);
    },
  });
};

export const useSubmitTournamentRoundScores = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      tournamentId,
      roundId,
      payload,
    }: {
      tournamentId: string;
      roundId: string;
      payload: SubmitTournamentScoresRequest;
    }) => submitTournamentRoundScores(tournamentId, roundId, payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoreboard', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'score-events', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'leaderboard', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', variables.tournamentId] }),
      ]);
    },
  });
};

export const useSubmitTournamentScoreEntry = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      tournamentId,
      roundId,
      payload,
    }: {
      tournamentId: string;
      roundId: string;
      payload: SubmitTournamentScoresRequest;
    }) => submitTournamentScoreEntry(tournamentId, roundId, payload),
    onSuccess: async (_result, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoreboard', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'score-events', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'leaderboard', variables.tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', variables.tournamentId] }),
      ]);
    },
  });
};

export const useConfirmTournamentPayment = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: ConfirmTournamentPaymentRequest) =>
      confirmTournamentPayment(payload),
    onSuccess: async (_result, variables) => {
      if (variables.tournamentId) {
        await queryClient.invalidateQueries({
          queryKey: [...TOURNAMENTS_QUERY_BASE, 'registrations', variables.tournamentId],
        });
      }
    },
  });
};

export const useDeleteTournament = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (tournamentId: string) => deleteTournament(tournamentId),
    onSuccess: async (_result, tournamentId) => {
      queryClient.removeQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'detail', tournamentId] });
      await queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE });
    },
  });
};

export const useHandicapConfig = (tournamentId?: string) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'handicap-config', tournamentId],
    queryFn: () => getHandicapConfig(tournamentId as string),
    enabled: Boolean(tournamentId),
  });

function useHandicapRefresh(tournamentId: string) {
  const refresh = useRegistrationsRefresh();
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'handicap-config', tournamentId] });
    await refresh(tournamentId);
  };
}

export const useUpdateHandicapConfig = (tournamentId: string) => {
  const refresh = useHandicapRefresh(tournamentId);
  return useMutation({
    mutationFn: (body: Partial<HandicapSwitches>) => updateHandicapConfig(tournamentId, body),
    onSuccess: refresh,
  });
};

export const useUploadHandicapChart = (tournamentId: string) => {
  const refresh = useHandicapRefresh(tournamentId);
  return useMutation({
    mutationFn: (file: File) => uploadHandicapChart(tournamentId, file),
    onSuccess: refresh,
  });
};

export const useRemovePlayerScore = (tournamentId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (v: { roundId: string; accountId: string; holeNumber: number }) =>
      removePlayerScore(tournamentId, v.roundId, v.accountId, v.holeNumber),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['public', 'scoreboard'] });
      await queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE });
    },
  });
};

/** Skipped holes and who is responsible; refreshes while the section is open on the page. */
export const useMissingScores = (tournamentId?: string, enabled = true) =>
  useQuery({
    queryKey: [...TOURNAMENTS_QUERY_BASE, 'missing-scores', tournamentId],
    queryFn: () => getMissingScores(tournamentId as string),
    enabled: Boolean(tournamentId) && enabled,
    refetchInterval: 30_000,
  });

export const useResetTournamentScoreboard = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (tournamentId: string) => resetTournamentScoreboard(tournamentId),
    onSuccess: async (_result, tournamentId) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoreboard', tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'score-events', tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'leaderboard', tournamentId] }),
        queryClient.invalidateQueries({ queryKey: [...TOURNAMENTS_QUERY_BASE, 'scoring-dashboard', tournamentId] }),
        queryClient.invalidateQueries({ queryKey: ['public', 'scoreboard'] }),
        queryClient.invalidateQueries({ queryKey: TOURNAMENTS_QUERY_BASE }),
      ]);
    },
  });
};
