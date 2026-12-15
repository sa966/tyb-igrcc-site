"use client";

import type { ExtendedLeaderboardEntry, HoleStat } from "@/components/dashboard/leaderboard-standings";
import type { RoundStandings } from "@/api/agents/dashboard";
import type { RoundScoresPayload } from "@/hooks/use-dashboard-realtime";

type ParticipantScore =
  NonNullable<RoundScoresPayload["participants"]>[number]["scores"] extends Array<infer T>
    ? NonNullable<T>
    : {
        holeNumber?: number | null;
        par?: number | null;
        strokes?: number | null;
        hcp?: number | null;
        net?: number | null;
      };

export function transformRoundScores(round: RoundScoresPayload): ExtendedLeaderboardEntry[] {
  if (!round || !Array.isArray(round.participants)) {
    return [];
  }

  const holeCount = round.holeCount ?? 18;
  const holeType =
    round.holeType ??
    (holeCount >= 18 ? "full_18" : holeCount > 9 ? "full_18" : "front_9");

  const entries: ExtendedLeaderboardEntry[] = round.participants.map((participant) => {
    const participantMeta = participant as unknown as {
      totalStrokes?: number | null;
      scoreToPar?: number | null;
      position?: number | null;
      positionDisplay?: string | null;
      thru?: number | null;
      thruDisplay?: string | null;
      lastUpdated?: string | null;
    };

    const scores: ParticipantScore[] = (participant.scores ?? [])
      .filter((score): score is ParticipantScore => Boolean(score))
      .sort((a, b) => (a.holeNumber ?? 0) - (b.holeNumber ?? 0));

    const computedTotalStrokes = scores.reduce(
      (sum, score) => sum + (score.strokes ?? 0),
      0,
    );
    const totalPar = scores.reduce((sum, score) => sum + (score.par ?? 0), 0);
    const computedScoreToPar = totalPar ? computedTotalStrokes - totalPar : 0;
    const totalStrokes =
      participantMeta.totalStrokes !== undefined && participantMeta.totalStrokes !== null
        ? participantMeta.totalStrokes
        : computedTotalStrokes;
    const scoreToPar =
      participantMeta.scoreToPar !== undefined && participantMeta.scoreToPar !== null
        ? participantMeta.scoreToPar
        : computedScoreToPar;

    const frontNine = createSegment(scores, 1, Math.min(9, holeCount));
    const backNine = holeCount > 9 ? createSegment(scores, 10, Math.min(18, holeCount)) : [];

    const firstName = participant.firstName ?? "";
    const lastName = participant.lastName ?? "";
    const derivedName = `${firstName} ${lastName}`.trim();
    const username = participant.username ?? (derivedName.length ? derivedName : participant.accountId);

    return {
      roundId: round.id,
      roundName: round.name,
      startDate: round.startDate ?? new Date().toISOString(),
      isComplete: Boolean(round.isComplete),
      tournamentId: round.tournamentId ?? null,
      tournamentName: round.tournamentName ?? null,
      accountId: participant.accountId,
      username,
      firstName,
      lastName,
      profileImageUrl: participant.profileImageUrl ?? null,
      totalStrokes,
      scoreToPar,
      lastUpdated: participantMeta.lastUpdated ?? round.updatedAt ?? new Date().toISOString(),
      position:
        participantMeta.position !== undefined && participantMeta.position !== null
          ? participantMeta.position
          : 0,
      positionDisplay:
        participantMeta.positionDisplay ??
        (participantMeta.position ? String(participantMeta.position) : "—"),
      thru:
        participantMeta.thru !== undefined && participantMeta.thru !== null
          ? participantMeta.thru
          : null,
      thruDisplay:
        participantMeta.thruDisplay ??
        (participantMeta.thru !== undefined && participantMeta.thru !== null
          ? String(participantMeta.thru)
          : "—"),
      frontNine,
      backNine,
      holeType,
    };
  });

  entries.sort((a, b) => {
    const aPos = a.position ?? 0;
    const bPos = b.position ?? 0;
    if (aPos > 0 && bPos > 0 && aPos !== bPos) return aPos - bPos;
    return a.totalStrokes - b.totalStrokes;
  });
  entries.forEach((entry, index) => {
    if (!entry.position || entry.position <= 0) {
      entry.position = index + 1;
      entry.positionDisplay = String(entry.position);
    }
  });

  return entries;
}

export function transformRoundStandings(round: RoundStandings): ExtendedLeaderboardEntry[] {
  if (!round || !Array.isArray(round.participants)) {
    return [];
  }

  const holeCount = round.holeCount ?? 18;
  const holeType =
    round.holeType ??
    (holeCount >= 18 ? "full_18" : holeCount > 9 ? "full_18" : "front_9");

  const entries: ExtendedLeaderboardEntry[] = round.participants.map((participant, index) => {
    const normalizedScores = Array.isArray(participant.scores)
      ? participant.scores.map((score) => ({
          holeNumber: score.holeNumber ?? 0,
          par: score.par ?? null,
          strokes: score.strokes ?? null,
          hcp: score.hcp ?? null,
          net: score.net ?? null,
        }))
      : [];

    const totalStrokes =
      participant.totalStrokes !== undefined && participant.totalStrokes !== null
        ? participant.totalStrokes
        : normalizedScores.reduce((sum, score) => sum + (score.strokes ?? 0), 0);

    const totalPar = normalizedScores.reduce((sum, score) => sum + (score.par ?? 0), 0);
    const scoreToPar =
      participant.scoreToPar !== undefined && participant.scoreToPar !== null
        ? participant.scoreToPar
        : totalPar
        ? totalStrokes - totalPar
        : 0;

    const frontNine = createSegment(normalizedScores, 1, Math.min(9, holeCount));
    const backNine = holeCount > 9 ? createSegment(normalizedScores, 10, Math.min(18, holeCount)) : [];

    const firstName = participant.firstName ?? "";
    const lastName = participant.lastName ?? "";
    const derivedName = `${firstName} ${lastName}`.trim();
    const username =
      participant.username ?? (derivedName.length ? derivedName : participant.accountId);

    return {
      roundId: round.id,
      roundName: round.name,
      startDate: round.startDate ?? new Date().toISOString(),
      isComplete: Boolean(round.isComplete),
      tournamentId: round.tournamentId ?? null,
      tournamentName: round.tournamentName ?? null,
      accountId: participant.accountId,
      username,
      firstName,
      lastName,
      profileImageUrl: participant.profileImageUrl ?? null,
      totalStrokes,
      scoreToPar,
      lastUpdated: round.updatedAt ?? new Date().toISOString(),
      position:
        participant.position !== undefined && participant.position !== null
          ? participant.position
          : index + 1,
      frontNine,
      backNine,
      holeType,
    };
  });

  entries.sort((a, b) => a.position - b.position);
  entries.forEach((entry, index) => {
    if (!entry.position || entry.position <= 0) {
      entry.position = index + 1;
    }
  });

  return entries;
}

function createSegment(scores: ParticipantScore[], start: number, end: number): HoleStat[] {
  if (end < start) return [];

  const map = new Map<number, HoleStat>();

  scores.forEach((score) => {
    const holeNumber = score?.holeNumber ?? 0;
    if (!holeNumber || holeNumber < start || holeNumber > end) return;
    map.set(holeNumber, toHoleStat(score));
  });

  return Array.from({ length: end - start + 1 }, (_, index) => {
    const holeNumber = start + index;
    return (
      map.get(holeNumber) ?? {
        hole: holeNumber,
        handicap: null,
        par: null,
        score: null,
        net: null,
      }
    );
  });
}

function toHoleStat(score: ParticipantScore): HoleStat {
  return {
    hole: score.holeNumber ?? 0,
    handicap: score.hcp ?? null,
    par: score.par ?? null,
    score: score.strokes ?? null,
    net: score.net ?? null,
  };
}

