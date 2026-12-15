"use client";

import { AccountLink } from "@/components/ops/account-link";

import { AppFormDialog } from "@/components/ui/app-dialog";
import { useUrlState } from "@/hooks/use-url-state";
import { PageTitle, SearchBox, TabNav } from "@/components/ops/page-kit";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { format } from "date-fns";
import { useSearchParams } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import {
  CheckCircle2,
  ChevronRight,
  ClipboardList,
  Trophy,
  Search,
  Send,
  ShieldCheck,
  UserPlus,
  Users,
} from "lucide-react";
import { toast } from "sonner";

import type {
  Round,
  RoundParticipant,
  RoundScore,
} from "@/api/schemas/rounds.schema";
import type { Tournament, TournamentRound } from "@/api/schemas/tournament.schema";
import type { Account } from "@/api/schemas/accounts.schema";
import { Label } from "@/components/ui/label";
import {
  LeaderboardHoleBreakdownGrid,
  LeaderboardStandingsTable,
} from "@/components/dashboard/leaderboard-standings";
import { AppDataTable } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAccounts, useCreateAccount } from "@/hooks/api/use-accounts";
import {
  useAddRoundParticipants,
  useAddRoundScores,
  useCompleteRound,
  useManagementRounds,
  useRemoveRoundParticipant,
  useRound,
  useRoundParticipants,
  useRoundScorecard,
  useRoundScores,
  useRoundScoreEvents,
} from "@/hooks/api/use-rounds";
import { useRoundStandings } from "@/hooks/api/use-round-standings";
import {
  useAddTournamentParticipants,
  useTournamentRounds,
  useTournaments,
} from "@/hooks/api/use-tournaments";
import {
  useDashboardRealtime,
  type RoundScoresPayload,
} from "@/hooks/use-dashboard-realtime";
import { useMe } from "@/hooks/use-me";
import { getErrorMessage } from "@/lib/errors";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { armCompletionAudio, playCompletionChime } from "@/lib/audio";
import { cn } from "@/lib/utils";
import {
  transformRoundScores,
  transformRoundStandings,
} from "@/lib/leaderboard-transforms";
import { useCanManage } from "@/hooks/use-access";

// Live updates arrive over the websocket; this slow poll only catches anything it missed.
const LIVE_FALLBACK_MS = 30_000;

type ScoreFormState = {
  holeNumber: string;
  strokes: string;
  notes: string;
  overrideLock: boolean;
};

const INITIAL_SCORE_FORM: ScoreFormState = {
  holeNumber: "",
  strokes: "",
  notes: "",
  overrideLock: false,
};

function parseUpdatedAt(value: string | null | undefined): number | null {
  if (!value) return null;
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function isBetterScore(
  candidate: RoundScore,
  existing: RoundScore | undefined,
) {
  if (!existing) return true;

  const candidateVersion =
    typeof candidate.scoreVersion === "number" ? candidate.scoreVersion : null;
  const existingVersion =
    typeof existing.scoreVersion === "number" ? existing.scoreVersion : null;
  if (candidateVersion !== null && existingVersion !== null) {
    return candidateVersion >= existingVersion;
  }

  const candidateUpdatedAt = parseUpdatedAt(candidate.updatedAt);
  const existingUpdatedAt = parseUpdatedAt(existing.updatedAt);
  if (candidateUpdatedAt !== null && existingUpdatedAt !== null) {
    return candidateUpdatedAt >= existingUpdatedAt;
  }

  return true;
}

function mergeScores(sources: RoundScore[][]): RoundScore[] {
  const merged = new Map<string, RoundScore>();
  sources.forEach((scores) => {
    scores.forEach((score) => {
      const accountId = score.accountId ?? null;
      const holeNumber = score.holeNumber ?? null;
      if (!accountId || typeof holeNumber !== "number") return;
      const key = `${accountId}:${holeNumber}`;
      const existing = merged.get(key);
      if (existing && !isBetterScore(score, existing)) return;
      merged.set(key, score);
    });
  });
  return Array.from(merged.values()).sort((a, b) => {
    const aHole = a.holeNumber ?? 0;
    const bHole = b.holeNumber ?? 0;
    if (aHole !== bHole) return aHole - bHole;
    return (a.accountId ?? "").localeCompare(b.accountId ?? "");
  });
}

function websocketRoundToScores(
  payload: RoundScoresPayload | null,
): RoundScore[] {
  if (!payload?.participants?.length) return [];
  const out: RoundScore[] = [];

  payload.participants.forEach((participant) => {
    const participantAccountId = participant.accountId ?? "";
    (participant.scores ?? []).forEach((score) => {
      if (!score) return;
      if (typeof score.holeNumber !== "number") return;
      out.push({
        id: score.id ?? null,
        roundId: score.roundId ?? payload.id ?? null,
        accountId: (score.accountId ?? participantAccountId) || null,
        holeNumber: score.holeNumber,
        strokes: score.strokes ?? null,
        par: score.par ?? null,
        hcp: score.hcp ?? null,
        net: score.net ?? null,
        notes: score.notes ?? null,
        createdAt: score.createdAt ?? null,
        updatedAt: score.updatedAt ?? null,
        enteredBy: null,
        strokeIndex: score.strokeIndex ?? null,
        metresGents: score.metresGents ?? null,
        metresLadies: score.metresLadies ?? null,
        account: null,
        scoreVersion: null,
      });
    });
  });

  return out;
}

function pickBestRoundSnapshot(options: {
  http: RoundScoresPayload | null;
  realtime: RoundScoresPayload | null;
}): RoundScoresPayload | null {
  const { http, realtime } = options;
  if (!http) return realtime;
  if (!realtime) return http;
  if (http.id !== realtime.id) return http;

  const httpUpdatedAt = parseUpdatedAt(http.updatedAt);
  const realtimeUpdatedAt = parseUpdatedAt(realtime.updatedAt);

  if (httpUpdatedAt === null || realtimeUpdatedAt === null) {
    return realtime;
  }

  return realtimeUpdatedAt >= httpUpdatedAt ? realtime : http;
}


function isTournamentRound(round: Round): boolean {
  const type = (round.type ?? "").toLowerCase();
  return Boolean(round.tournamentId || round.tournamentName || type.includes("tournament"));
}


export function MarshalClient() {
  const canManage = useCanManage();
  const searchParams = useSearchParams();
  const [selectedRoundId, setSelectedRoundId] = useState<string | null>(null);
  const [selectedTournamentIdForDirectory, setSelectedTournamentIdForDirectory] = useState<
    string | null
  >(null);
  const [leaderboardOpen, setLeaderboardOpen] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const [participantSearch, setParticipantSearch] = useState("");
  const [participantAccountId, setParticipantAccountId] = useState("");
  const [scoringAccountId, setScoringAccountId] = useState("");
  const [scoringPlayerSearch, setScoringPlayerSearch] = useState("");
  const [scoreForm, setScoreForm] =
    useState<ScoreFormState>(INITIAL_SCORE_FORM);
  const debouncedSearchTerm = useDebouncedValue(searchTerm, 180);
  const debouncedParticipantSearch = useDebouncedValue(participantSearch, 250);

  const realtimeEnabled = Boolean(selectedRoundId);
  const {
    latestRound: realtimeLatestRound,
    latestTournamentScoreboard,
    subscribeToRoundScores,
    unsubscribeFromRoundScores,
    subscribeToTournamentScoreboard,
    unsubscribeFromTournamentScoreboard,
  } = useDashboardRealtime({ enabled: realtimeEnabled });

  const roundsQuery = useManagementRounds(
    {
      isComplete: false,
      pageSize: 100,
    },
    {
      staleTime: 15_000,
      refetchInterval: LIVE_FALLBACK_MS,
    },
  );
  const tournamentsQuery = useTournaments({ page: 1, pageSize: 1000 });
  const addParticipantsMutation = useAddRoundParticipants();
  const addTournamentParticipantsMutation = useAddTournamentParticipants();
  const addScoresMutation = useAddRoundScores();
  const completeRoundMutation = useCompleteRound();
  const removeParticipantMutation = useRemoveRoundParticipant();
  const { confirm, dialogProps: confirmDialogProps } = useConfirm();

  const activeRounds = useMemo(() => {
    const rounds = roundsQuery.data?.items ?? [];
    return rounds
      .sort((a, b) => {
        const aStart = `${a.startDate ?? ""} ${a.startTime ?? ""}`;
        const bStart = `${b.startDate ?? ""} ${b.startTime ?? ""}`;
        return aStart.localeCompare(bStart);
      });
  }, [roundsQuery.data?.items]);

  const visibleTournaments = useMemo(() => {
    const tournaments = tournamentsQuery.data?.items ?? [];
    const search = debouncedSearchTerm.trim().toLowerCase();
    const filtered = tournaments.filter((tournament) => {
      if (!search) return true;
      return [tournament.name, tournament.tournamentCode, tournament.status]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(search));
    });
    return filtered.sort((a, b) =>
      (a.startDate ?? "").localeCompare(b.startDate ?? ""),
    );
  }, [debouncedSearchTerm, tournamentsQuery.data?.items]);

  const setFocusRound = useCallback((roundId: string | null) => {
    setSelectedRoundId(roundId);
    setScoreForm({ ...INITIAL_SCORE_FORM, holeNumber: "1" });
    setParticipantAccountId("");
    setParticipantSearch("");
    setLeaderboardOpen(false);
    setDetailsOpen(false);
  }, []);

  useEffect(() => {
    const tournamentId = searchParams.get("tournamentId");
    if (!tournamentId) return;
    if (selectedTournamentIdForDirectory === tournamentId) return;
    if (!visibleTournaments.some((tournament) => tournament.id === tournamentId)) {
      return;
    }
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      setSelectedTournamentIdForDirectory(tournamentId);
    });
    return () => {
      cancelled = true;
    };
  }, [searchParams, selectedTournamentIdForDirectory, visibleTournaments]);

  const selectedRound = useMemo<Round | null>(() => {
    if (!selectedRoundId) return null;
    return (
      roundsQuery.data?.items?.find((round) => round.id === selectedRoundId) ??
      null
    );
  }, [roundsQuery.data?.items, selectedRoundId]);

  const roundDetailQuery = useRound(selectedRoundId ?? undefined, {
    enabled: Boolean(selectedRoundId),
    staleTime: 10_000,
    refetchInterval: selectedRoundId ? LIVE_FALLBACK_MS : false,
  });
  const { refetch: refetchRoundDetail } = roundDetailQuery;
  const participantsQuery = useRoundParticipants(selectedRoundId ?? undefined, {
    enabled: Boolean(selectedRoundId),
    staleTime: 10_000,
    refetchInterval: selectedRoundId ? LIVE_FALLBACK_MS : false,
  });
  const { refetch: refetchParticipants } = participantsQuery;
  const roundScoresQuery = useRoundScores(selectedRoundId ?? undefined, {
    enabled: Boolean(selectedRoundId),
    staleTime: 5_000,
    refetchInterval: selectedRoundId ? LIVE_FALLBACK_MS : false,
  });
  const { refetch: refetchRoundScores } = roundScoresQuery;
  const scorecardQuery = useRoundScorecard(selectedRoundId ?? undefined, {
    enabled: Boolean(selectedRoundId) && detailsOpen,
    staleTime: 60_000,
  });
  const standingsQuery = useRoundStandings({
    roundId: selectedRoundId,
    enabled: Boolean(selectedRoundId),
  });
  const { refetch: refetchStandings } = standingsQuery;
  const scoreEventsQuery = useRoundScoreEvents(
    selectedRoundId ?? undefined,
    {
      since_seq: 0,
      limit: 30,
    },
    {
      enabled: Boolean(selectedRoundId),
      staleTime: 5_000,
      refetchInterval: selectedRoundId ? LIVE_FALLBACK_MS : false,
    },
  );
  const { refetch: refetchScoreEvents } = scoreEventsQuery;

  const selectedRoundData = roundDetailQuery.data ?? selectedRound ?? null;
  const selectedTournamentId = selectedRoundData?.tournamentId ?? null;
  const selectedRoundIsTournament = useMemo(() => {
    if (!selectedRoundData) return false;
    return isTournamentRound(selectedRoundData);
  }, [selectedRoundData]);
  const tournamentIdForRoundList =
    selectedTournamentIdForDirectory ?? selectedTournamentId ?? undefined;
  const tournamentRoundsQuery = useTournamentRounds(tournamentIdForRoundList);
  const tournamentRounds = useMemo<TournamentRound[]>(
    () => tournamentRoundsQuery.data ?? [],
    [tournamentRoundsQuery.data],
  );

  useEffect(() => {
    if (!selectedTournamentIdForDirectory) return;
    if (selectedRoundId) return;
    if (!tournamentRounds.length) return;

    const next = tournamentRounds
      .slice()
      .filter((round) => (round.isComplete ?? round.is_complete) !== true)
      .sort(
        (a, b) =>
          (a.roundNumber ?? a.round_number ?? 0) -
          (b.roundNumber ?? b.round_number ?? 0),
      )[0];

    const liveRoundId = next?.roundId ?? next?.round_id ?? null;
    if (!liveRoundId) return;
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      setFocusRound(liveRoundId);
    });
    return () => {
      cancelled = true;
    };
  }, [
    selectedRoundId,
    selectedTournamentIdForDirectory,
    setFocusRound,
    tournamentRounds,
  ]);
  const participants = useMemo(
    () => participantsQuery.data ?? selectedRoundData?.participants ?? [],
    [participantsQuery.data, selectedRoundData?.participants],
  );
  const scoreParticipantOptions = useMemo(() => {
    const search = scoringPlayerSearch.trim().toLowerCase();
    const options = participants
      .filter(
        (
          participant,
        ): participant is RoundParticipant & { accountId: string } =>
          Boolean(participant.accountId),
      )
      .map((participant) => ({
        id: participant.accountId,
        label: participantDisplayName(participant),
        status: participant.status ?? "active",
      }));

    if (!search) return options;
    return options.filter((option) =>
      option.label.toLowerCase().includes(search),
    );
  }, [participants, scoringPlayerSearch]);
  const effectiveScoringAccountId = useMemo(() => {
    if (
      scoringAccountId &&
      participants.some((participant) => participant.accountId === scoringAccountId)
    ) {
      return scoringAccountId;
    }
    return participants.find((participant) => participant.accountId)?.accountId ?? "";
  }, [participants, scoringAccountId]);

  const participantScoresFromDetail = useMemo(() => {
    const fromParticipants = (selectedRoundData?.participants ?? []).flatMap(
      (participant) => participant.scores ?? [],
    );
    return fromParticipants;
  }, [selectedRoundData?.participants]);



  const participantIds = useMemo(
    () =>
      new Set(
        participants
          .map((participant) => participant.accountId ?? "")
          .filter(Boolean),
      ),
    [participants],
  );

  const accountsQuery = useAccounts(
    {
      page: 1,
      pageSize: 50,
      search: debouncedParticipantSearch.trim() || undefined,
      isActive: true,
    },
    {
      enabled: Boolean(selectedRoundId),
    },
  );

  const availableAccounts = useMemo(() => {
    return (accountsQuery.data?.items ?? []).filter(
      (account) => !participantIds.has(account.id),
    );
  }, [accountsQuery.data?.items, participantIds]);

  const standingsEntries = useMemo(() => {
    if (!standingsQuery.data) return [];
    return transformRoundStandings(standingsQuery.data);
  }, [standingsQuery.data]);

  useEffect(() => {
    if (!selectedRoundId) return;
    subscribeToRoundScores(selectedRoundId);
    if (selectedTournamentId) {
      subscribeToTournamentScoreboard(selectedTournamentId);
    }

    return () => {
      unsubscribeFromRoundScores(selectedRoundId);
      if (selectedTournamentId) {
        unsubscribeFromTournamentScoreboard(selectedTournamentId);
      }
    };
  }, [
    selectedRoundId,
    selectedTournamentId,
    subscribeToRoundScores,
    unsubscribeFromRoundScores,
    subscribeToTournamentScoreboard,
    unsubscribeFromTournamentScoreboard,
  ]);

  useEffect(() => {
    if (!selectedRoundId) return;
    if (!selectedTournamentId) return;
    if (!latestTournamentScoreboard) return;
    if (latestTournamentScoreboard.tournamentId !== selectedTournamentId) return;

    void Promise.all([
      refetchRoundDetail(),
      refetchParticipants(),
      refetchRoundScores(),
      refetchStandings(),
      refetchScoreEvents(),
    ]);
  }, [
    latestTournamentScoreboard,
    selectedRoundId,
    selectedTournamentId,
    refetchParticipants,
    refetchRoundDetail,
    refetchRoundScores,
    refetchScoreEvents,
    refetchStandings,
  ]);

  const websocketScoresForRound = useMemo(() => {
    if (!selectedRoundId) return [];
    if (!realtimeLatestRound) return [];
    if (realtimeLatestRound.id !== selectedRoundId) return [];
    return websocketRoundToScores(realtimeLatestRound);
  }, [realtimeLatestRound, selectedRoundId]);

  const mergedScoresForRound = useMemo(() => {
    return mergeScores([
      participantScoresFromDetail,
      roundScoresQuery.data ?? [],
      websocketScoresForRound,
    ]);
  }, [
    participantScoresFromDetail,
    roundScoresQuery.data,
    websocketScoresForRound,
  ]);

  const focusedLatestRound = useMemo(() => {
    if (!selectedRoundData) return null;
    if (!participants.length) return null;
    const round = selectedRoundData as Round & {
      code?: string;
      startingHole?: number;
      tournamentId?: string | null;
      tournamentName?: string | null;
    };

    const scoresByAccount = new Map<string, RoundScore[]>();
    mergedScoresForRound.forEach((score) => {
      if (!score.accountId) return;
      const existing = scoresByAccount.get(score.accountId) ?? [];
      existing.push(score);
      scoresByAccount.set(score.accountId, existing);
    });

    const participantsWithScores = participants.map((participant) => ({
      id: participant.id ?? participant.accountId ?? undefined,
      accountId: participant.accountId ?? "",
      status: participant.status ?? undefined,
      firstName:
        participant.firstName ?? participant.account?.firstName ?? null,
      lastName: participant.lastName ?? participant.account?.lastName ?? null,
      username: participant.username ?? participant.account?.username ?? null,
      profileImageUrl:
        participant.profileImageUrl ??
        participant.account?.profileImageUrl ??
        null,
      handicap: participant.handicap ?? null,
      totalStrokes: participant.totalStrokes ?? null,
      scores: scoresByAccount.get(participant.accountId ?? "") ?? [],
    }));

    return {
      id: round.id,
      name: round.name ?? "",
      type: round.type ?? undefined,
      gameFormatId: round.gameFormatId ?? undefined,
      code: round.code ?? undefined,
      holeType: round.holeType ?? undefined,
      holeCount: round.holeCount ?? undefined,
      startingHole: round.startingHole ?? undefined,
      startDate: round.startDate ?? undefined,
      startTime: round.startTime ?? null,
      endDate: round.endDate ?? null,
      notes: round.notes ?? null,
      isComplete: Boolean(round.isComplete),
      createdBy: round.createdBy ?? undefined,
      createdAt: round.createdAt ?? undefined,
      updatedAt: round.updatedAt ?? undefined,
      tournamentId: round.tournamentId ?? null,
      tournamentName: round.tournamentName ?? null,
      participants: participantsWithScores,
    } as RoundScoresPayload;
  }, [mergedScoresForRound, participants, selectedRoundData]);

  const focusedRealtimeRound = useMemo(() => {
    if (!selectedRoundId) return null;
    if (!realtimeLatestRound) return null;
    return realtimeLatestRound.id === selectedRoundId
      ? realtimeLatestRound
      : null;
  }, [realtimeLatestRound, selectedRoundId]);

  const latestRoundEntries = useMemo(() => {
    const source = pickBestRoundSnapshot({
      http: focusedLatestRound,
      realtime: focusedRealtimeRound,
    });
    if (!source) return null;

    const scoresByAccount = new Map<string, RoundScore[]>();
    mergedScoresForRound.forEach((score) => {
      if (!score.accountId) return;
      const existing = scoresByAccount.get(score.accountId) ?? [];
      existing.push(score);
      scoresByAccount.set(score.accountId, existing);
    });

    const next = {
      ...source,
      participants: (source.participants ?? []).map((participant) => ({
        ...participant,
        scores:
          scoresByAccount.get(participant.accountId) ??
          participant.scores ??
          [],
      })),
    } satisfies RoundScoresPayload;

    return transformRoundScores(next);
  }, [focusedLatestRound, focusedRealtimeRound, mergedScoresForRound]);

  const holeNumbers = useMemo(() => {
    const holes = scorecardQuery.data?.holes ?? [];
    const numbers = holes
      .map((hole) => hole.holeNumber ?? null)
      .filter(
        (value): value is number =>
          typeof value === "number" && Number.isFinite(value),
      );
    if (numbers.length) return numbers;

    const count = selectedRoundData?.holeCount ?? null;
    if (!count || count < 1) return [];
    return Array.from({ length: count }, (_, index) => index + 1);
  }, [scorecardQuery.data?.holes, selectedRoundData?.holeCount]);

  const scoresMatrix = useMemo(() => {
    const scores = mergedScoresForRound;
    const byAccount = new Map<string, Map<number, RoundScore>>();
    scores.forEach((score) => {
      const accountId = score.accountId ?? null;
      const hole = score.holeNumber ?? null;
      if (!accountId || typeof hole !== "number") return;
      const existing =
        byAccount.get(accountId) ?? new Map<number, RoundScore>();
      existing.set(hole, score);
      byAccount.set(accountId, existing);
    });
    return byAccount;
  }, [mergedScoresForRound]);

  const suggestHoleNumber = useCallback(
    (accountId: string): string => {
      if (!accountId) return "";
      if (!holeNumbers.length) return "";
      const scoresForPlayer = scoresMatrix.get(accountId);
      if (!scoresForPlayer?.size) return String(holeNumbers[0]);

      const nextMissing =
        holeNumbers.find((hole) => !scoresForPlayer.has(hole)) ?? null;
      if (nextMissing) return String(nextMissing);

      const lastHole = Math.max(...Array.from(scoresForPlayer.keys()));
      const next = Math.min(lastHole + 1, holeNumbers[holeNumbers.length - 1]);
      return String(next);
    },
    [holeNumbers, scoresMatrix],
  );

  const previewEntries = latestRoundEntries ?? standingsEntries;
  const topTwoEntries = previewEntries.slice(0, 2);
  const leaderboardEntries = previewEntries;
  const leaderboardWinner = leaderboardEntries[0];
  const liveRoundCount = activeRounds.length;

  const handleAddParticipant = () => {
    if (!selectedRoundId) return;
    if (!participantAccountId) {
      toast.error("Choose a player to add.");
      return;
    }

    if (selectedRoundIsTournament && selectedTournamentId) {
      addTournamentParticipantsMutation.mutate(
        {
          tournamentId: selectedTournamentId,
          payload: {
            approve: true,
            participants: [
              {
                accountId: participantAccountId,
                registrationRole: "player",
              },
            ],
          },
        },
        {
          onSuccess: async () => {
            toast.success("Player added to tournament");
            setParticipantAccountId("");
            setParticipantSearch("");
            await Promise.allSettled([
              refetchRoundDetail(),
              refetchParticipants(),
              refetchStandings(),
            ]);
          },
          onError: (error) =>
            toast.error(getErrorMessage(error, "Unable to add player")),
        },
      );
      return;
    }

    addParticipantsMutation.mutate(
      {
        roundId: selectedRoundId,
        payload: {
          participants: [participantAccountId],
        },
      },
      {
        onSuccess: async () => {
          toast.success("Player added to round");
          setParticipantAccountId("");
          setParticipantSearch("");
          await Promise.allSettled([
            refetchRoundDetail(),
            refetchParticipants(),
            refetchStandings(),
          ]);
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to add player")),
      },
    );
  };

  const handleRecordScore = () => {
    if (!selectedRoundId) return;
    if (!effectiveScoringAccountId || !scoreForm.holeNumber || !scoreForm.strokes) {
      toast.error("Player, hole number, and strokes are required.");
      return;
    }

    const holeNumber = Number.parseInt(scoreForm.holeNumber, 10);
    const strokes = Number.parseInt(scoreForm.strokes, 10);
    if (
      !Number.isFinite(holeNumber) ||
      holeNumber < 1 ||
      !Number.isFinite(strokes) ||
      strokes < 0
    ) {
      toast.error("Enter valid score values.");
      return;
    }

    addScoresMutation.mutate(
      {
        roundId: selectedRoundId,
        payload: {
          overrideLock: scoreForm.overrideLock,
          scores: [
            {
              accountId: effectiveScoringAccountId,
              holeNumber,
              strokes,
              notes: scoreForm.notes.trim() || undefined,
            },
          ],
        },
      },
      {
        onSuccess: () => {
          toast.success("Score recorded");
          setScoreForm((prev) => ({
            ...prev,
            strokes: "",
            notes: "",
            holeNumber: prev.holeNumber
              ? String(Math.max(1, Number(prev.holeNumber) + 1))
              : "",
          }));
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to record score")),
      },
    );
  };

  const handleRemoveParticipant = (participant: RoundParticipant) => {
    if (!selectedRoundId) return;
    const participantId = participant.id ?? participant.accountId ?? "";
    if (!participantId) return;
    const roundId = selectedRoundId;

    // Removing a player from a live round drops them (and their card) from
    // the round mid-play -- confirm first.
    confirm({
      title: "Remove player from round?",
      description: `${participantDisplayName(participant)} will be removed from this live round while it is in play.`,
      confirmLabel: "Remove player",
      onConfirm: () =>
        removeParticipantMutation.mutateAsync(
          {
            roundId,
            participantId: participant.id ?? "",
            accountId: participant.accountId ?? null,
          },
          {
            onSuccess: () => toast.success("Player removed from round"),
          },
        ),
    });
  };

  const isFocused = Boolean(selectedRoundId);

  const [view, setView] = useUrlState<"rounds" | "team">("view", "rounds", ["rounds", "team"]);
  const { account: currentAccount } = useMe();
  const isMarshalAdmin = currentAccount?.accountType === "admin";
  const marshalTeamQuery = useAccounts(
    { page: 1, pageSize: 100, accountType: "marshal" },
    { enabled: view === "team" },
  );

  const focusedTournamentRounds = useMemo(() => {
    if (!tournamentRounds.length) return [];
    return tournamentRounds
      .filter((round) => (round.isComplete ?? round.is_complete) !== true)
      .sort((a, b) => (a.roundNumber ?? a.round_number ?? 0) - (b.roundNumber ?? b.round_number ?? 0));
  }, [tournamentRounds]);

  return (
    <div className="flex flex-col gap-6">
      <ConfirmDialog {...confirmDialogProps} />
      <PageTitle title="Live scoring" subtitle={`${liveRoundCount} live`} />
      <TabNav
        label="Live scoring views"
        value={view}
        onChange={(value) => setView(value as typeof view)}
        tabs={[
          { label: "Live rounds", value: "rounds" },
          { label: "Marshals", value: "team" },
        ]}
      />
      <div className="flex flex-col gap-3">

        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <SearchBox value={searchTerm} onChange={setSearchTerm} placeholder="Search tournaments" />
          {selectedTournamentIdForDirectory ? (
            <Button
              type="button"
              variant="ghost"
              className="h-11 rounded-md px-4"
              onClick={() => {
                setSelectedTournamentIdForDirectory(null);
                setFocusRound(null);
              }}
            >
              <ChevronRight className="mr-2 h-4 w-4 rotate-180" />
              Back to tournaments
            </Button>
          ) : null}
          {isFocused ? (
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="ghost"
                className="rounded-md"
                onClick={() => setFocusRound(null)}
              >
                <ChevronRight className="mr-2 h-4 w-4 rotate-180" />
                Back
              </Button>{" "}
              <Button
                type="button"
                variant="secondary"
                className="rounded-md"
                onClick={() => {
                  if (!selectedRoundId) return;
                  setLeaderboardOpen(true);
                }}
              >
                <Trophy className="mr-2 h-4 w-4" />
                Leaderboard
              </Button>
            </div>
          ) : null}
        </div>
      </div>

      {view === "team" ? (
        <MarshalTeamPanel
          accounts={marshalTeamQuery.data?.items ?? []}
          isLoading={marshalTeamQuery.isLoading}
          isAdmin={isMarshalAdmin}
        />
      ) : !isFocused ? (
        <TournamentDirectory
          tournaments={visibleTournaments}
          tournamentId={selectedTournamentIdForDirectory}
          tournamentRounds={tournamentRounds}
          selectedRoundId={selectedRoundId}
          onSelectTournament={setSelectedTournamentIdForDirectory}
          onSelectRound={setFocusRound}
        />
      ) : (
        <div className="grid gap-6 xl:grid-cols-[24rem_minmax(0,1fr)]">
          <aside className="space-y-4">
            <PanelShell
              title="Round preview"
              accent
            >
              <div className="space-y-4">
                <RoundMeta round={selectedRoundData} />
                <StatCard label="Players" value={String(participants.length)} />
                <div className="flex flex-wrap gap-2">
                  {canManage ? (
                    <Button
                      type="button"
                      className="rounded-md"
                      disabled={completeRoundMutation.isPending}
                      onClick={() => {
                        if (!selectedRoundId) return;
                        void armCompletionAudio();
                        completeRoundMutation.mutate(selectedRoundId, {
                          onSuccess: () => {
                            void playCompletionChime();
                            toast.success("Round completed");
                            setLeaderboardOpen(true);
                          },
                          onError: (error) =>
                            toast.error(
                              getErrorMessage(error, "Unable to complete round"),
                            ),
                        });
                      }}
                    >
                      <CheckCircle2 className="mr-2 h-4 w-4" />
                      {completeRoundMutation.isPending
                        ? "Completing..."
                        : "Complete"}
                    </Button>
                  ) : null}
                </div>
              </div>
            </PanelShell>

            <PanelShell
              title="Tournament rounds"
            >
              {focusedTournamentRounds.length ? (
                <div className="space-y-2">
                  {focusedTournamentRounds.map((round) => {
                    const liveRoundId = round.roundId ?? round.round_id ?? "";
                    const isSelected =
                      Boolean(liveRoundId) && selectedRoundId === liveRoundId;
                    const label =
                      round.roundName ??
                      round.round_name ??
                      round.name ??
                      "Untitled round";
                    const roundNumber =
                      round.roundNumber ?? round.round_number ?? null;
                    const startDate =
                      round.roundDate ??
                      round.round_date ??
                      round.startDate ??
                      round.start_date ??
                      null;
                    const startTime = round.startTime ?? round.start_time ?? null;
                    const isComplete = (round.isComplete ?? round.is_complete) === true;
                    return (
                      <button
                        key={round.id ?? liveRoundId}
                        type="button"
                        onClick={() => {
                          if (!liveRoundId) {
                            toast.error("This tournament round is missing a roundId.");
                            return;
                          }
                          setFocusRound(liveRoundId);
                        }}
                        className={cn(
                          "w-full rounded-md border px-4 py-3 text-left transition hover:bg-muted",
                          isSelected
                            ? "border-primary/45 bg-muted"
                            : "border-border bg-card",
                        )}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-foreground">
                              {roundNumber ? `Round ${roundNumber}` : "Round"} •{" "}
                              {label}
                            </p>
                            <p className="truncate text-xs text-muted-foreground">
                              {isComplete ? "Complete" : "Live"}
                            </p>
                          </div>
                          <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold uppercase text-primary">
                            {isComplete ? "complete" : "live"}
                          </span>
                        </div>
                        <div className="mt-2 text-xs text-muted-foreground">
                          {startDate ? formatDateTime(startDate, startTime) : "—"}
                        </div>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <EmptyState
                  title="No tournament rounds"
                />
              )}
            </PanelShell>

            {canManage ? (
              <PanelShell
                title="Add player"
              >
                <div className="space-y-3">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={participantSearch}
                      onChange={(event) =>
                        setParticipantSearch(event.target.value)
                      }
                      placeholder="Search accounts"
                      className="h-11 rounded-md border-primary/15 bg-card pl-9 text-sm text-foreground"
                    />
                  </div>
                  <Select
                    value={participantAccountId}
                    onValueChange={setParticipantAccountId}
                  >
                    <SelectTrigger className="h-11 rounded-md border-primary/15 bg-card text-sm text-foreground">
                      <SelectValue
                        placeholder={
                          accountsQuery.isLoading
                            ? "Loading accounts..."
                            : "Select player"
                        }
                      />
                    </SelectTrigger>
                    <SelectContent className="max-h-64 rounded-md border border-border bg-card text-sm text-foreground">
                      {availableAccounts.length ? (
                        availableAccounts.map((account) => (
                          <SelectItem key={account.id} value={account.id}>
                            {accountDisplayName(
                              account.firstName,
                              account.lastName,
                              account.username,
                              account.email,
                              account.id,
                            )}
                          </SelectItem>
                        ))
                      ) : (
                        <div className="px-3 py-2 text-xs text-muted-foreground">
                          No accounts available
                        </div>
                      )}
                    </SelectContent>
                  </Select>
                  <Button
                    type="button"
                    className="w-full rounded-md"
                    variant="secondary"
                    onClick={handleAddParticipant}
                    disabled={
                      addParticipantsMutation.isPending ||
                      addTournamentParticipantsMutation.isPending
                    }
                  >
                    <UserPlus className="mr-2 h-4 w-4" />
                    {addParticipantsMutation.isPending ||
                    addTournamentParticipantsMutation.isPending
                      ? "Adding..."
                      : selectedRoundIsTournament
                        ? "Add to tournament"
                        : "Add to round"}
                  </Button>
                </div>
              </PanelShell>
            ) : null}

            {canManage ? (
              <PanelShell
                title="Record score"
              >
                <div className="grid gap-3">
                  <Input
                    value={scoringPlayerSearch}
                    onChange={(event) => setScoringPlayerSearch(event.target.value)}
                    placeholder="Find player"
                    className="h-11 rounded-md border-primary/15 bg-card text-sm text-foreground"
                  />
                  <div className="flex flex-wrap gap-2 rounded-md border border-border bg-card p-3">
                    {scoreParticipantOptions.length ? (
                      scoreParticipantOptions.map((option) => (
                        <Button
                          key={option.id}
                          type="button"
                          variant={scoringAccountId === option.id ? "default" : "secondary"}
                          className={cn(
                            "h-9 rounded-md px-3 text-xs",
                            effectiveScoringAccountId === option.id
                              ? "bg-primary text-white hover:bg-primary/90"
                              : "bg-muted text-foreground hover:bg-accent",
                          )}
                          onClick={() => {
                            setScoringAccountId(option.id);
                            setScoreForm((prev) => {
                              if (prev.holeNumber) return prev;
                              return { ...prev, holeNumber: suggestHoleNumber(option.id) || "1" };
                            });
                          }}
                        >
                          {option.label}
                        </Button>
                      ))
                    ) : (
                      <p className="px-2 py-1 text-xs text-muted-foreground">
                        Add a player first
                      </p>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <Input
                      type="number"
                      min="1"
                      value={scoreForm.holeNumber}
                      onChange={(event) =>
                        setScoreForm((prev) => ({
                          ...prev,
                          holeNumber: event.target.value,
                        }))
                      }
                      placeholder="Hole"
                      className="h-11 rounded-md border-primary/15 bg-card text-sm text-foreground"
                    />
                    <Input
                      type="number"
                      min="0"
                      value={scoreForm.strokes}
                      onChange={(event) =>
                        setScoreForm((prev) => ({
                          ...prev,
                          strokes: event.target.value,
                        }))
                      }
                      placeholder="Strokes"
                      className="h-11 rounded-md border-primary/15 bg-card text-sm text-foreground"
                    />
                  </div>
                  <Input
                    value={scoreForm.notes}
                    onChange={(event) =>
                      setScoreForm((prev) => ({
                        ...prev,
                        notes: event.target.value,
                      }))
                    }
                    placeholder="Notes"
                    className="h-11 rounded-md border-primary/15 bg-card text-sm text-foreground"
                  />
                  <label className="flex items-center gap-3 rounded-md border border-border bg-background px-4 py-3 text-sm text-foreground">
                    <Checkbox
                      checked={scoreForm.overrideLock}
                      onCheckedChange={(checked) =>
                        setScoreForm((prev) => ({
                          ...prev,
                          overrideLock: checked === true,
                        }))
                      }
                    />
                    Override locked score
                  </label>
                  <Button
                    type="button"
                    className="w-full rounded-md"
                    onClick={handleRecordScore}
                    disabled={addScoresMutation.isPending}
                  >
                    <Send className="mr-2 h-4 w-4" />
                    {addScoresMutation.isPending
                      ? "Recording..."
                      : "Record score"}
                  </Button>
                </div>
              </PanelShell>
            ) : null}

            <PanelShell
              title="Players"
            >
              <div className="space-y-2">
                {participants.length ? (
                  participants.map((participant) => (
                    <div
                      key={participant.id ?? participant.accountId}
                      className="flex items-center justify-between gap-3 rounded-md border border-border bg-card px-3 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-foreground">
                          <AccountLink accountId={participant.accountId ?? participant.account?.id}>{participantDisplayName(participant)}</AccountLink>
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {participant.status ?? "active"}
                        </p>
                      </div>
                      {canManage ? (
                        <Button
                          type="button"
                          variant="ghost"
                          className="rounded-md px-3"
                          onClick={() => handleRemoveParticipant(participant)}
                          disabled={removeParticipantMutation.isPending}
                        >
                          Remove
                        </Button>
                      ) : null}
                    </div>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No players on this round yet.
                  </p>
                )}
              </div>
            </PanelShell>
          </aside>

          <section className="space-y-5">
            <PanelShell
              title="Standings"
            >
              {previewEntries.length ? (
                <div className="space-y-5">
                  <LeaderboardStandingsTable entries={previewEntries} />
                  <div className="grid gap-5 lg:grid-cols-2">
                    <ComparisonCard entries={topTwoEntries} />
                    <EventFeed events={scoreEventsQuery.data ?? []} />
                  </div>
                  <LeaderboardHoleBreakdownGrid entries={previewEntries} />
                </div>
              ) : (
                <EmptyState
                  title="No standings yet"
                />
              )}
            </PanelShell>

            <PanelShell
              title="Scorecards"
            >
              {participants.length && holeNumbers.length ? (
                <ScorecardsTable
                  participants={participants}
                  holeNumbers={holeNumbers}
                  scoresMatrix={scoresMatrix}
                />
              ) : (
                <EmptyState
                  title="No scorecard data yet"
                />
              )}
            </PanelShell>
          </section>
        </div>
      )}

      <Dialog open={leaderboardOpen} onOpenChange={setLeaderboardOpen}>
        <DialogContent className="max-h-[calc(100vh-2rem)] w-[min(1440px,calc(100vw-1rem))] max-w-none overflow-y-auto rounded-lg border-border bg-card p-0 sm:max-w-none">
          <div className="border-b border-border bg-background px-5 py-4">
            <DialogHeader className="text-left">
              <DialogTitle className="flex items-center gap-2 text-lg font-semibold text-foreground">
                <Trophy className="h-5 w-5 text-amber-500" />
                {selectedRoundData?.name ?? "Leaderboard"}
              </DialogTitle>
              <DialogDescription className="text-sm text-muted-foreground">
                {selectedRoundData?.isComplete
                  ? "Final standings for the completed round."
                  : "Current standings for the focused round."}
              </DialogDescription>
            </DialogHeader>
          </div>
          <div className="space-y-5 px-5 py-5">
            {leaderboardWinner ? (
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-border bg-background p-4 sm:col-span-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-muted-foreground">
                    <Trophy className="h-4 w-4" />
                    Champion
                  </div>
                  <p className="mt-2 text-2xl font-semibold text-foreground">
                    {leaderboardWinner.firstName || leaderboardWinner.lastName
                      ? `${leaderboardWinner.firstName ?? ""} ${leaderboardWinner.lastName ?? ""}`.trim()
                      : leaderboardWinner.username}
                  </p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {leaderboardWinner.scoreToPar < 0
                      ? `${leaderboardWinner.scoreToPar} to par`
                      : leaderboardWinner.scoreToPar === 0
                        ? "Even par"
                        : `+${leaderboardWinner.scoreToPar} to par`}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-card p-4">
                  <p className="text-[11px] font-semibold text-muted-foreground">
                    Round status
                  </p>
                  <p className="mt-1 text-lg font-semibold text-foreground">
                    {selectedRoundData?.isComplete ? "Completed" : "Live"}
                  </p>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {selectedRoundData?.playerCount ?? participants.length ?? 0}{" "}
                    players
                  </p>
                </div>
              </div>
            ) : null}
            <LeaderboardStandingsTable entries={leaderboardEntries} compact />
            <LeaderboardHoleBreakdownGrid entries={leaderboardEntries} />
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function TournamentDirectory({
  tournaments,
  tournamentId,
  tournamentRounds,
  selectedRoundId,
  onSelectTournament,
  onSelectRound,
}: {
  tournaments: Tournament[];
  tournamentId: string | null;
  tournamentRounds: TournamentRound[];
  selectedRoundId: string | null;
  onSelectTournament: (tournamentId: string) => void;
  onSelectRound: (roundId: string) => void;
}) {
  const tournamentColumns = useMemo<ColumnDef<Tournament>[]>(
    () => [
      {
        accessorKey: "name",
        header: "Tournament",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="text-sm font-semibold text-foreground">
              {row.original.name ?? "Tournament"}
            </span>
            <span className="text-xs text-muted-foreground">
              {row.original.tournamentCode ?? row.original.id ?? ""}
            </span>
          </div>
        ),
      },
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {(row.original.status ?? "—").replace(/_/g, " ")}
          </span>
        ),
      },
      {
        id: "schedule",
        header: "Schedule",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.startDate ?? "—"} – {row.original.endDate ?? "—"}
          </span>
        ),
      },
      {
        id: "roundsCount",
        header: "Rounds",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.roundsCount ?? row.original.numberOfRounds ?? "—"}
          </span>
        ),
      },
    ],
    [],
  );

  if (!tournamentId) {
    return (
      <AppDataTable<Tournament>
        data={tournaments}
        columns={tournamentColumns}
        variant="flat"
        selection={{ getRowId: (t) => t.id, exportName: "marshal-tournaments" }}
        toolbar={<div />}
        header={
          <p className="text-sm font-semibold text-foreground">
            Tournaments
          </p>
        }
        emptyState={{
          title: "No tournaments",
        }}
        onRowClick={(tournament) => {
          const nextTournamentId = tournament.id ?? "";
          if (!nextTournamentId) {
            toast.error("This tournament is missing an id.");
            return;
          }
          onSelectTournament(nextTournamentId);
        }}
      />
    );
  }

  if (!tournamentRounds.length) {
    return (
      <EmptyState
        title="No tournament rounds"
      />
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
      {tournamentRounds
        .slice()
        .sort(
          (a, b) =>
            (a.roundNumber ?? a.round_number ?? 0) -
            (b.roundNumber ?? b.round_number ?? 0),
        )
        .map((round) => (
          <TournamentRoundTile
            key={String(round.roundId ?? round.round_id ?? round.id ?? "")}
            round={round}
            selectedRoundId={selectedRoundId}
            onSelectRound={onSelectRound}
          />
        ))}
    </div>
  );
}

function TournamentRoundTile({
  round,
  selectedRoundId,
  onSelectRound,
}: {
  round: TournamentRound;
  selectedRoundId: string | null;
  onSelectRound: (roundId: string) => void;
}) {
  const liveRoundId = round.roundId ?? round.round_id ?? null;
  const isSelected = Boolean(liveRoundId) && selectedRoundId === liveRoundId;
  const label = round.roundName ?? round.round_name ?? round.name ?? "Round";
  const roundNumber = round.roundNumber ?? round.round_number ?? null;
  const startDate = round.roundDate ?? round.round_date ?? round.startDate ?? round.start_date ?? null;
  const startTime = round.startTime ?? round.start_time ?? null;
  const isComplete = (round.isComplete ?? round.is_complete) === true;

  return (
    <button
      type="button"
      onClick={() => {
        if (!liveRoundId) {
          toast.error("This tournament round is missing a roundId.");
          return;
        }
        onSelectRound(liveRoundId);
      }}
      className={cn(
        "rounded-lg border border-border bg-card p-4 text-left transition hover:bg-muted",
        isSelected
          ? "border-primary/50 ring-2 ring-ring"
          : "border-border",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-foreground">
            {roundNumber ? `Round ${roundNumber}` : "Round"} • {label}
          </p>
          <p className="mt-1 truncate text-xs text-muted-foreground">
            {startDate ? formatDateTime(startDate, startTime) : "—"}
          </p>
        </div>
        <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold uppercase text-primary">
          {isComplete ? "complete" : "live"}
        </span>
      </div>
    </button>
  );
}

function RoundMeta({ round }: { round: Round | null }) {
  if (!round) {
    return (
      <EmptyState
        title="No round selected"
      />
    );
  }

  return (
    <div className="space-y-3 rounded-lg border border-border bg-background p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold text-muted-foreground">
            Selected round
          </p>
          <h2 className="text-xl font-semibold text-foreground">
            {round.name ?? "Untitled round"}
          </h2>
        </div>
        <span className="rounded-full bg-card px-3 py-1 text-[11px] font-semibold uppercase text-primary">
          {round.status ?? "in progress"}
        </span>
      </div>

      <div className="grid gap-2 text-sm text-foreground">
        <MetaRow label="Type" value={round.type ?? "—"} />
        <MetaRow label="Hole type" value={round.holeType ?? "—"} />
        <MetaRow label="Hole count" value={round.holeCount ?? "—"} />
        <MetaRow
          label="Players"
          value={round.playerCount ?? round.participants?.length ?? "—"}
        />
        <MetaRow
          label="Schedule"
          value={formatDateTime(round.startDate, round.startTime)}
        />
        <MetaRow label="Notes" value={round.notes ?? "—"} />
      </div>
    </div>
  );
}

function ComparisonCard({
  entries,
}: {
  entries:
    | ReturnType<typeof transformRoundScores>
    | ReturnType<typeof transformRoundStandings>;
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground">
        <Users className="h-4 w-4" />
        Player comparison
      </div>
      {entries.length >= 2 ? (
        <div className="grid grid-cols-2 gap-3">
          {entries.slice(0, 2).map((entry) => (
            <div
              key={entry.accountId}
              className="rounded-md border border-border bg-background p-3"
            >
              <p className="truncate text-sm font-semibold text-foreground">
                <AccountLink accountId={entry.accountId}>{entry.firstName || entry.lastName
                  ? `${entry.firstName ?? ""} ${entry.lastName ?? ""}`.trim()
                  : entry.username}</AccountLink>
              </p>
              <dl className="mt-2 space-y-1 text-xs text-muted-foreground">
                <MetaRow
                  label="To par"
                  value={formatSigned(entry.scoreToPar)}
                  compact
                />
                <MetaRow
                  label="Total"
                  value={String(entry.totalStrokes)}
                  compact
                />
                <MetaRow
                  label="Thru"
                  value={entry.isComplete ? "F" : "—"}
                  compact
                />
              </dl>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          Add another player to compare.
        </p>
      )}
    </div>
  );
}

function EventFeed({
  events,
}: {
  events: Array<{
    seq?: number | null;
    eventType?: string | null;
    accountId?: string | null;
    holeNumber?: number | null;
    createdAt?: string | null;
  }>;
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground">
        <ClipboardList className="h-4 w-4" />
        Score events
      </div>
      {events.length ? (
        <div className="space-y-2">
          {events.slice(0, 8).map((event, index) => (
            <div
              key={`${event.seq ?? index}-${event.accountId ?? index}`}
              className="rounded-xl border border-border bg-muted px-3 py-2 text-xs text-foreground"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">
                  {event.eventType ?? "score_event"}
                </span>
                <span className="text-muted-foreground">
                  Seq {event.seq ?? "—"}
                </span>
              </div>
              <p className="mt-1 text-muted-foreground">
                Player {event.accountId ?? "—"} • Hole {event.holeNumber ?? "—"}
              </p>
              {event.createdAt ? (
                <p className="mt-1 text-muted-foreground">
                  {formatDateTime(event.createdAt)}
                </p>
              ) : null}
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">No score events yet.</p>
      )}
    </div>
  );
}

function ScorecardsTable({
  participants,
  holeNumbers,
  scoresMatrix,
}: {
  participants: RoundParticipant[];
  holeNumbers: number[];
  scoresMatrix: Map<string, Map<number, RoundScore>>;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-card">
      <table className="min-w-max border-separate border-spacing-0 text-xs text-foreground">
        <thead>
          <tr className="bg-muted">
            <th className="sticky left-0 z-10 border-b border-border bg-muted px-3 py-2 text-left font-semibold">
              Player
            </th>
            {holeNumbers.map((hole) => (
              <th
                key={hole}
                className="border-b border-border px-3 py-2 text-center font-semibold"
              >
                {hole}
              </th>
            ))}
            <th className="border-b border-border px-3 py-2 text-center font-semibold">
              Total
            </th>
          </tr>
        </thead>
        <tbody>
          {participants.map((participant) => {
            const accountId = participant.accountId ?? "";
            const byHole = accountId ? scoresMatrix.get(accountId) : undefined;
            const computedTotal = holeNumbers.reduce((sum, hole) => {
              const strokes = byHole?.get(hole)?.strokes ?? null;
              return sum + (typeof strokes === "number" ? strokes : 0);
            }, 0);
            const total =
              byHole?.size
                ? computedTotal
                : typeof participant.totalStrokes === "number"
                  ? participant.totalStrokes
                  : computedTotal;

            return (
              <tr
                key={
                  participant.id ??
                  participant.accountId ??
                  participantDisplayName(participant)
                }
              >
                <td className="sticky left-0 z-10 border-b border-border bg-card px-3 py-2 text-left font-semibold">
                  <AccountLink accountId={participant.accountId ?? participant.account?.id}>{participantDisplayName(participant)}</AccountLink>
                </td>
                {holeNumbers.map((hole) => {
                  const strokes = byHole?.get(hole)?.strokes ?? null;
                  return (
                    <td
                      key={hole}
                      className="border-b border-border px-3 py-2 text-center tabular-nums"
                    >
                      {typeof strokes === "number" ? strokes : "—"}
                    </td>
                  );
                })}
                <td className="border-b border-border px-3 py-2 text-center font-semibold tabular-nums">
                  {total || "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function PanelShell({
  title,
  description,
  accent = false,
  children,
}: {
  title: string;
  description?: string;
  accent?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      className={cn(
        "rounded-lg border border-border bg-card p-4",
        accent && "border-primary/20",
      )}
    >
      <div className="mb-4">
        <p className="text-sm font-semibold text-foreground">
          {title}
        </p>
        {description ? (
          <p className="text-xs text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

function EmptyState({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="rounded-md border border-dashed border-border bg-background px-4 py-8 text-center">
      <p className="text-sm font-semibold text-foreground">{title}</p>
      {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
    </div>
  );
}


function MarshalTeamPanel({
  accounts,
  isLoading,
  isAdmin,
}: {
  accounts: Account[];
  isLoading: boolean;
  isAdmin: boolean;
}) {
  const createMutation = useCreateAccount();

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({
    firstName: "",
    lastName: "",
    email: "",
    phoneNumber: "",
  });

  const handleSubmit = () => {
    const firstName = createForm.firstName.trim();
    const lastName = createForm.lastName.trim();
    const email = createForm.email.trim();
    if (!firstName || !lastName) {
      toast.error("First and last name are required");
      return;
    }
    if (!email) {
      toast.error("Email is required so the new marshal can set their password");
      return;
    }
    createMutation.mutate(
      {
        firstName,
        lastName,
        email,
        phoneNumber: createForm.phoneNumber.trim() || undefined,
        accountType: "marshal" as const,
      },
      {
        onSuccess: async () => {
          setCreateOpen(false);
          setCreateForm({
            firstName: "",
            lastName: "",
            email: "",
            phoneNumber: "",
          });
          toast.success("Marshal added", {
            description: `A password-setup email was sent to ${email}.`,
          });
        },
        onError: (error: unknown) => {
          const message =
            getErrorMessage(error, "Unable to add marshal");
          toast.error(message);
        },
      },
    );
  };

  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-4 w-4 shrink-0 text-primary" />
          <div>
            <h2 className="text-base font-semibold text-foreground">
              Marshal team
            </h2>
            <p className="text-xs text-muted-foreground">
              Everyone with marshal access across the club.
            </p>
          </div>
        </div>
        {isAdmin ? (
          <Button
            type="button"
            className="rounded-md"
            onClick={() => setCreateOpen(true)}
          >
            <UserPlus className="mr-2 h-4 w-4" />
            Add marshal
          </Button>
        ) : (
          <p className="text-xs text-muted-foreground">
            Only admins can invite new marshals.
          </p>
        )}
      </div>

      <div className="p-4">
        {isLoading ? (
          <div className="flex flex-col gap-2">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="h-14 animate-pulse rounded-md bg-background"
              />
            ))}
          </div>
        ) : accounts.length === 0 ? (
          <EmptyState
            title="No marshals yet"
            description={undefined}
          />
        ) : (
          <div className="divide-y divide-border rounded-md border border-border">
            {accounts.map((account) => (
              <div
                key={account.id}
                className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-primary/10 text-xs font-semibold text-primary">
                    {initialsOf(account)}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-foreground">
                      {accountDisplayName(
                        account.firstName,
                        account.lastName,
                        account.username,
                        account.email,
                      )}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {account.email ?? account.username ?? "No contact on file"}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <span className="text-muted-foreground">
                    Added {formatDate(account.createdAt)}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 font-medium",
                      account.isActive === false
                        ? "bg-muted text-muted-foreground"
                        : "bg-primary/10 text-primary",
                    )}
                  >
                    {account.isActive === false ? "Inactive" : "Active"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <AppFormDialog
        as="sheet"
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="New marshal"
        onSubmit={() => handleSubmit()}
        submitLabel="Add marshal"
        isSubmitting={createMutation.isPending}
      >

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="grid gap-1.5">
                <Label htmlFor="marshal-first-name">First name</Label>
                <Input
                  id="marshal-first-name"
                  value={createForm.firstName}
                  onChange={(event) =>
                    setCreateForm((prev) => ({
                      ...prev,
                      firstName: event.target.value,
                    }))
                  }
                  placeholder="e.g. Aisha"
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="marshal-last-name">Last name</Label>
                <Input
                  id="marshal-last-name"
                  value={createForm.lastName}
                  onChange={(event) =>
                    setCreateForm((prev) => ({
                      ...prev,
                      lastName: event.target.value,
                    }))
                  }
                  placeholder="e.g. Bello"
                />
              </div>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="marshal-email">Email</Label>
              <Input
                id="marshal-email"
                type="email"
                value={createForm.email}
                onChange={(event) =>
                  setCreateForm((prev) => ({
                    ...prev,
                    email: event.target.value,
                  }))
                }
                placeholder="marshal@example.com"
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="marshal-phone">
                Phone number (optional)
              </Label>
              <Input
                id="marshal-phone"
                type="tel"
                value={createForm.phoneNumber}
                onChange={(event) =>
                  setCreateForm((prev) => ({
                    ...prev,
                    phoneNumber: event.target.value,
                  }))
                }
                placeholder="+234..."
              />
            </div>
      </AppFormDialog>
    </section>
  );
}

function initialsOf(account: Account): string {
  const first = account.firstName?.[0] ?? "";
  const last = account.lastName?.[0] ?? "";
  return (
    (first + last).toUpperCase() ||
    (account.username ?? account.email ?? "M").slice(0, 1).toUpperCase()
  );
}


function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-card px-3 py-3">
      <p className="text-[11px] font-semibold text-muted-foreground">
        {label}
      </p>
      <p className="mt-1 text-lg font-semibold text-foreground">{value}</p>
    </div>
  );
}


function MetaRow({
  label,
  value,
  compact = false,
}: {
  label: string;
  value: string | number;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-3",
        compact && "text-xs",
      )}
    >
      <span className="font-medium text-muted-foreground">{label}</span>
      <span className="text-right font-semibold text-foreground">{value}</span>
    </div>
  );
}

function accountDisplayName(
  firstName?: string | null,
  lastName?: string | null,
  username?: string | null,
  email?: string | null,
  fallback?: string,
) {
  const fullName = [firstName, lastName].filter(Boolean).join(" ").trim();
  return fullName || username || email || fallback || "Account";
}

function participantDisplayName(participant: RoundParticipant) {
  const account = participant.account;
  return accountDisplayName(
    account?.firstName ?? participant.firstName,
    account?.lastName ?? participant.lastName,
    account?.username ?? participant.username,
    account?.email,
    participant.accountId ?? participant.id ?? "Player",
  );
}

function formatDate(value?: string | null) {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return format(parsed, "MMM d, yyyy");
}

function formatDateTime(date?: string | null, time?: string | null) {
  if (!date && !time) return "—";
  const parts = [formatDate(date), time ? time.slice(0, 5) : null].filter(
    Boolean,
  );
  return parts.join(" • ");
}

function formatSigned(value?: number | null) {
  if (typeof value !== "number") return "—";
  if (value > 0) return `+${value}`;
  if (value === 0) return "E";
  return String(value);
}







function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debouncedValue, setDebouncedValue] = useState(value);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedValue(value);
    }, delayMs);

    return () => {
      window.clearTimeout(timer);
    };
  }, [delayMs, value]);

  return debouncedValue;
}
