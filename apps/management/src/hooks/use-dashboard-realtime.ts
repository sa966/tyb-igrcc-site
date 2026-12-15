const MAX_LIST_LENGTH = 200;

const normalizeRoundsPayload = (payload: unknown): DashboardRoundSummary[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    roundId: String(item.round_id ?? item.roundId ?? ""),
    roundName: String(item.round_name ?? item.roundName ?? ""),
    roundType: String(item.round_type ?? item.roundType ?? ""),
    startDate: String(item.start_date ?? item.startDate ?? ""),
    startTime:
      typeof item.start_time === "string" ? item.start_time : (item.startTime as string | null) ?? null,
    endDate:
      typeof item.end_date === "string" ? item.end_date : (item.endDate as string | null) ?? null,
    holeType: String(item.hole_type ?? item.holeType ?? ""),
    holeCount: Number(item.hole_count ?? item.holeCount ?? 0),
    isComplete: Boolean(item.is_complete ?? item.isComplete ?? false),
    createdBy: String(item.created_by ?? item.createdBy ?? ""),
    participantCount: Number(item.participant_count ?? item.participantCount ?? 0),
    activeParticipants: Number(item.active_participants ?? item.activeParticipants ?? 0),
    completedParticipants: Number(item.completed_participants ?? item.completedParticipants ?? 0),
    invitedParticipants: Number(item.invited_participants ?? item.invitedParticipants ?? 0),
    tournamentId:
      typeof item.tournament_id === "string"
        ? item.tournament_id
        : (item.tournamentId as string | null) ?? null,
    tournamentName:
      typeof item.tournament_name === "string"
        ? item.tournament_name
        : (item.tournamentName as string | null) ?? null,
    tournamentStatus:
      typeof item.tournament_status === "string"
        ? item.tournament_status
        : (item.tournamentStatus as string | null) ?? null,
  }));
};

const normalizeLeaderboardsPayload = (payload: unknown): DashboardLeaderboardEntry[] => {
  if (!Array.isArray(payload)) return [];

  const result: DashboardLeaderboardEntry[] = [];

  (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).forEach((item) => {
    const roundId = String(item.round_id ?? item.roundId ?? "");
    const roundName = String(item.round_name ?? item.roundName ?? "");
    const startDate = String(item.start_date ?? item.startDate ?? new Date().toISOString());
    const isComplete = Boolean(item.is_complete ?? item.isComplete ?? false);
    const tournamentId =
      typeof item.tournament_id === "string"
        ? item.tournament_id
        : (item.tournamentId as string | null) ?? null;
    const tournamentName =
      typeof item.tournament_name === "string"
        ? item.tournament_name
        : (item.tournamentName as string | null) ?? null;

    const leaderboardRows = Array.isArray(item.leaderboard) ? item.leaderboard : null;

    const extractTotals = (record: Record<string, unknown>) => {
      const totalStrokes =
        Number(
          record.total_strokes ??
            record.totalStrokes ??
            record.strokes ??
            record.score ??
            record.gross_score ??
            record.grossScore ??
            0,
        ) || 0;
      const scoreToPar =
        Number(
          record.score_to_par ??
            record.scoreToPar ??
            record.to_par ??
            record.toPar ??
            record.relative_to_par ??
            record.relativeToPar ??
            0,
        ) || 0;
      const lastUpdated =
        (record.last_updated as string) ??
        (record.lastUpdated as string) ??
        (record.updated_at as string) ??
        new Date().toISOString();

      return { totalStrokes, scoreToPar, lastUpdated };
    };

    if (leaderboardRows && leaderboardRows.length > 0) {
      leaderboardRows.forEach((row, index) => {
        const rowRecord = row as Record<string, unknown>;
        const accountId = String(rowRecord.account_id ?? rowRecord.accountId ?? "");
        if (!accountId) return;
        const { totalStrokes, scoreToPar, lastUpdated } = extractTotals(rowRecord);
        result.push({
          roundId,
          roundName,
          startDate,
          isComplete,
          tournamentId,
          tournamentName,
          accountId,
          username: String(rowRecord.username ?? ""),
          firstName: String(rowRecord.first_name ?? rowRecord.firstName ?? ""),
          lastName: String(rowRecord.last_name ?? rowRecord.lastName ?? ""),
          totalStrokes,
          scoreToPar,
          lastUpdated,
          position: Number(rowRecord.position ?? index + 1),
        });
      });
    } else {
      const accountId = String(item.account_id ?? item.accountId ?? "");
      if (!accountId) return;
      const { totalStrokes, scoreToPar, lastUpdated } = extractTotals(item);
      result.push({
        roundId,
        roundName,
        startDate,
        isComplete,
        tournamentId,
        tournamentName,
        accountId,
        username: String(item.username ?? ""),
        firstName: String(item.first_name ?? item.firstName ?? ""),
        lastName: String(item.last_name ?? item.lastName ?? ""),
        totalStrokes,
        scoreToPar,
        lastUpdated,
        position: Number(item.position ?? 0),
      });
    }
  });

  result.sort((a, b) => a.position - b.position);

  return result;
};
import { useCallback, useEffect, useRef, useState } from "react";
import Cookies from "js-cookie";
import { COOKIE_KEYS } from "@/constants";
import { websocketUrl } from "@/lib/ws-url";

// import { API_BASE_URL } from "@/api/client";
import type {
  DashboardLeaderboardEntry,
  DashboardHandicapProgression,
  DashboardMembershipSummary,
  DashboardOverviewMetrics,
  DashboardPaymentSummary,
  DashboardPlayerPerformance,
  DashboardRevenueSummary,
  DashboardRoundSummary,
  DashboardTeeTimeUtilization,
  DashboardTournamentSummary,
} from "@/api/agents/dashboard";

type DashboardSection =
  | "overview"
  | "memberships"
  | "payments"
  | "revenue"
  | "tee_time_utilization"
  | "player_performance"
  | "handicap_progression"
  | "tournaments"
  | "rounds"
  | "leaderboards"
  | "round_scores";

type DashboardSectionUpdateMessage = {
  type: "dashboard_section_update";
  timestamp?: string;
  section: DashboardSection | string;
  data: unknown;
};

type DashboardUpdateMessage = {
  type: "dashboard_update";
  timestamp?: string;
  sections: string[];
  data: Record<string, unknown>;
};

type DashboardRoundScoresMessage = {
  type: "round_scores_update";
  timestamp?: string;
  roundId: string;
  round: RoundScoresPayload;
};

type TournamentScoreboardUpdateMessage = {
  type: "tournament_scoreboard_update";
  timestamp?: string;
  sequence?: number;
  tournamentId: string;
  scoreboard: Record<string, unknown>;
};

type TournamentScoreEventMessage = {
  type: "tournament_score_event";
  timestamp?: string;
  sequence?: number;
  event: {
    tournamentId: string;
    roundId?: string;
    saved?: unknown;
  };
};

type WebSocketMessage =
  | DashboardSectionUpdateMessage
  | DashboardUpdateMessage
  | DashboardRoundScoresMessage
  | TournamentScoreboardUpdateMessage
  | TournamentScoreEventMessage
  | Record<string, unknown>;

export type DashboardRealtimeSnapshot = {
  metrics?: DashboardOverviewMetrics;
  membershipPlans?: DashboardMembershipSummary[];
  payments?: DashboardPaymentSummary[];
  revenue?: DashboardRevenueSummary[];
  teeTimeUtilisation?: DashboardTeeTimeUtilization[];
  playerPerformance?: DashboardPlayerPerformance[];
  handicapProgression?: DashboardHandicapProgression[];
  tournaments?: DashboardTournamentSummary[];
  rounds?: DashboardRoundSummary[];
  leaderboards?: DashboardLeaderboardEntry[];
};

type SocketEventHandlers = {
  open: (event: Event) => void;
  message: (event: MessageEvent) => void;
  close: (event: CloseEvent) => void;
  error: (event: Event) => void;
};

const websocketURL = () => websocketUrl();
const DEBUG_DASHBOARD_REALTIME = process.env.NEXT_PUBLIC_DEBUG_DASHBOARD_REALTIME === "true";

const toCamelCase = (key: string) =>
  key.replace(/_([a-z])/g, (_, char: string) => char.toUpperCase());

const castOverviewMetrics = (value: unknown): DashboardOverviewMetrics => {
  if (!value || typeof value !== "object") return {};
  const source = value as Record<string, unknown>;
  const result: DashboardOverviewMetrics = {};

  Object.entries(source).forEach(([rawKey, rawValue]) => {
    const key = toCamelCase(rawKey);
    if (typeof rawValue === "number") {
      (result as Record<string, number>)[key] = rawValue;
      return;
    }
    if (typeof rawValue === "string") {
      const numeric = Number(rawValue);
      if (!Number.isNaN(numeric)) {
        (result as Record<string, number>)[key] = numeric;
        return;
      }
      (result as Record<string, unknown>)[key] = rawValue;
      return;
    }
    (result as Record<string, unknown>)[key] = rawValue;
  });

  return result;
};


const normalizeRoundScoresPayload = (value: unknown): RoundScoresPayload | null => {
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, unknown>;
  if (!record.id || typeof record.id !== "string") return null;
  return record as RoundScoresPayload;
};

const normalizeMemberships = (payload: unknown): DashboardMembershipSummary[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    membershipPlanId: String(item.membership_plan_id ?? item.membershipPlanId ?? ""),
    planName: String(item.plan_name ?? item.planName ?? ""),
    membershipType: String(item.membership_type ?? item.membershipType ?? ""),
    durationMonths: Number(item.duration_months ?? item.durationMonths ?? 0),
    basePrice: Number(item.base_price ?? item.basePrice ?? 0),
    finalPrice: Number(item.final_price ?? item.finalPrice ?? 0),
    discountPercentage: Number(item.discount_percentage ?? item.discountPercentage ?? 0),
    benefits: (item.benefits as Record<string, unknown>) ?? {},
    totalMembers: Number(item.total_members ?? item.totalMembers ?? 0),
    activeMembers: Number(item.active_members ?? item.activeMembers ?? 0),
    pendingMembers: Number(item.pending_members ?? item.pendingMembers ?? 0),
    cancelledMembers: Number(item.cancelled_members ?? item.cancelledMembers ?? 0),
    expiredMembers: Number(item.expired_members ?? item.expiredMembers ?? 0),
    totalRevenue: Number(item.total_revenue ?? item.totalRevenue ?? 0),
    firstStartDate:
      typeof item.first_start_date === "string" ? item.first_start_date : (item.firstStartDate as string | null) ?? null,
    lastEndDate:
      typeof item.last_end_date === "string" ? item.last_end_date : (item.lastEndDate as string | null) ?? null,
  }));
};

const normalizePayments = (payload: unknown): DashboardPaymentSummary[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    paymentDate: String(item.payment_date ?? item.paymentDate ?? ""),
    totalPayments: Number(item.total_payments ?? item.totalPayments ?? 0),
    successfulPayments: Number(item.successful_payments ?? item.successfulPayments ?? 0),
    pendingPayments: Number(item.pending_payments ?? item.pendingPayments ?? 0),
    failedPayments: Number(item.failed_payments ?? item.failedPayments ?? 0),
    refundedPayments: Number(item.refunded_payments ?? item.refundedPayments ?? 0),
    totalSuccessAmount: Number(item.total_success_amount ?? item.totalSuccessAmount ?? 0),
    grossAmount: Number(item.gross_amount ?? item.grossAmount ?? 0),
    paystackAmount: Number(item.paystack_amount ?? item.paystackAmount ?? 0),
    manualAmount: Number(item.manual_amount ?? item.manualAmount ?? 0),
    walletSpendAmount: Number(item.wallet_spend_amount ?? item.walletSpendAmount ?? 0),
  }));
};

const normalizeRevenue = (payload: unknown): DashboardRevenueSummary[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    revenueMonth: String(item.revenue_month ?? item.revenueMonth ?? ""),
    totalBookings: Number(item.total_bookings ?? item.totalBookings ?? 0),
    totalRevenue: Number(item.total_revenue ?? item.totalRevenue ?? 0),
    averageBookingValue: Number(item.average_booking_value ?? item.averageBookingValue ?? 0),
    uniqueCustomers: Number(item.unique_customers ?? item.uniqueCustomers ?? 0),
    totalPlayers: Number(item.total_players ?? item.totalPlayers ?? 0),
    averageGroupSize: Number(item.average_group_size ?? item.averageGroupSize ?? 0),
  }));
};

const normalizeTeeTimeUtilization = (payload: unknown): DashboardTeeTimeUtilization[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    teeDate: String(item.tee_date ?? item.teeDate ?? ""),
    teeHour: Number(item.tee_hour ?? item.teeHour ?? 0),
    totalTeeTimes: Number(item.total_tee_times ?? item.totalTeeTimes ?? 0),
    bookedTeeTimes: Number(item.booked_tee_times ?? item.bookedTeeTimes ?? 0),
    utilizationPercentage: Number(item.utilization_percentage ?? item.utilizationPercentage ?? 0),
    averagePrice:
      item.average_price !== undefined && item.average_price !== null
        ? Number(item.average_price)
        : (item.averagePrice as number | null) ?? null,
    totalRevenue:
      item.total_revenue !== undefined && item.total_revenue !== null
        ? Number(item.total_revenue)
        : (item.totalRevenue as number | null) ?? null,
    averageGroupSize:
      item.average_group_size !== undefined && item.average_group_size !== null
        ? Number(item.average_group_size)
        : (item.averageGroupSize as number | null) ?? null,
  }));
};

const normalizePlayerPerformance = (payload: unknown): DashboardPlayerPerformance[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    accountId: String(item.account_id ?? item.accountId ?? ""),
    username: String(item.username ?? ""),
    firstName: String(item.first_name ?? item.firstName ?? ""),
    lastName: String(item.last_name ?? item.lastName ?? ""),
    handicap:
      item.handicap !== undefined && item.handicap !== null ? Number(item.handicap) : null,
    totalRounds: Number(item.total_rounds ?? item.totalRounds ?? 0),
    averageScore:
      item.average_score !== undefined && item.average_score !== null
        ? Number(item.average_score)
        : (item.averageScore as number | null) ?? null,
    bestScore:
      item.best_score !== undefined && item.best_score !== null
        ? Number(item.best_score)
        : (item.bestScore as number | null) ?? null,
    worstScore:
      item.worst_score !== undefined && item.worst_score !== null
        ? Number(item.worst_score)
        : (item.worstScore as number | null) ?? null,
    roundsUnderPar: Number(item.rounds_under_par ?? item.roundsUnderPar ?? 0),
    roundsPar: Number(item.rounds_par ?? item.roundsPar ?? 0),
    roundsOverPar: Number(item.rounds_over_par ?? item.roundsOverPar ?? 0),
    underParPercentage:
      item.under_par_percentage !== undefined && item.under_par_percentage !== null
        ? Number(item.under_par_percentage)
        : (item.underParPercentage as number | null) ?? null,
    lastRoundDate:
      typeof item.last_round_date === "string"
        ? item.last_round_date
        : (item.lastRoundDate as string | null) ?? null,
    firstRoundDate:
      typeof item.first_round_date === "string"
        ? item.first_round_date
        : (item.firstRoundDate as string | null) ?? null,
  }));
};

const normalizeHandicapProgression = (payload: unknown): DashboardHandicapProgression[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    accountId: String(item.account_id ?? item.accountId ?? ""),
    username: String(item.username ?? ""),
    firstName: String(item.first_name ?? item.firstName ?? ""),
    lastName: String(item.last_name ?? item.lastName ?? ""),
    roundDate: String(item.round_date ?? item.roundDate ?? ""),
    strokes: Number(item.strokes ?? 0),
    parTotal: Number(item.par_total ?? item.parTotal ?? 0),
    scoreToPar: Number(item.score_to_par ?? item.scoreToPar ?? 0),
    currentHandicap:
      item.current_handicap !== undefined && item.current_handicap !== null
        ? Number(item.current_handicap)
        : (item.currentHandicap as number | null) ?? null,
    previousScore:
      item.previous_score !== undefined && item.previous_score !== null
        ? Number(item.previous_score)
        : (item.previousScore as number | null) ?? null,
    scoreChange:
      item.score_change !== undefined && item.score_change !== null
        ? Number(item.score_change)
        : (item.scoreChange as number | null) ?? null,
  }));
};

const normalizeTournaments = (payload: unknown): DashboardTournamentSummary[] => {
  if (!Array.isArray(payload)) return [];
  return (payload as Array<Record<string, unknown>>).slice(0, MAX_LIST_LENGTH).map((item) => ({
    tournamentId: String(item.tournament_id ?? item.tournamentId ?? ""),
    tournamentName: String(item.tournament_name ?? item.tournamentName ?? ""),
    format: String(item.format ?? ""),
    status: String(item.status ?? ""),
    startDate: String(item.start_date ?? item.startDate ?? ""),
    endDate: String(item.end_date ?? item.endDate ?? ""),
    numberOfRounds: Number(item.number_of_rounds ?? item.numberOfRounds ?? 0),
    isActive: Boolean(item.is_active ?? item.isActive ?? false),
    scheduledRounds: Number(item.scheduled_rounds ?? item.scheduledRounds ?? 0),
    completedRounds: Number(item.completed_rounds ?? item.completedRounds ?? 0),
    remainingRounds: Number(item.remaining_rounds ?? item.remainingRounds ?? 0),
    firstRoundDate:
      typeof item.first_round_date === "string"
        ? item.first_round_date
        : (item.firstRoundDate as string | null) ?? null,
    lastRoundDate:
      typeof item.last_round_date === "string"
        ? item.last_round_date
        : (item.lastRoundDate as string | null) ?? null,
    totalRegistrations: Number(item.total_registrations ?? item.totalRegistrations ?? 0),
    confirmedRegistrations: Number(item.confirmed_registrations ?? item.confirmedRegistrations ?? 0),
    pendingRegistrations: Number(item.pending_registrations ?? item.pendingRegistrations ?? 0),
    cancelledRegistrations: Number(item.cancelled_registrations ?? item.cancelledRegistrations ?? 0),
    totalTeams: Number(item.total_teams ?? item.totalTeams ?? 0),
    recordedResults: Number(item.recorded_results ?? item.recordedResults ?? 0),
  }));
};


export type RoundScoresPayload = {
  id: string;
  name: string;
  type?: string;
  gameFormatId?: string;
  code?: string;
  holeType?: string;
  holeCount?: number;
  startingHole?: number;
  startDate?: string;
  startTime?: string | null;
  endDate?: string | null;
  notes?: string | null;
  isComplete?: boolean;
  createdBy?: string;
  createdAt?: string;
  updatedAt?: string;
  tournamentId?: string | null;
  tournamentName?: string | null;
  participants?: Array<{
    id?: string;
    accountId: string;
    status?: string;
    firstName?: string | null;
    lastName?: string | null;
    username?: string | null;
    profileImageUrl?: string | null;
    handicap?: number | null;
    totalStrokes?: number | null;
    scores?: Array<{
      id?: string | null;
      roundId?: string | null;
      accountId?: string | null;
      teeBoxId?: string | null;
      holeNumber?: number | null;
      strokes?: number | null;
      par?: number | null;
      hcp?: number | null;
      net?: number | null;
      notes?: string | null;
      createdAt?: string | null;
      updatedAt?: string | null;
      strokeIndex?: number | null;
      metresGents?: number | null;
      metresLadies?: number | null;
    } | null> | null;
  }>;
};

type UseDashboardRealtimeReturn = {
  snapshot: DashboardRealtimeSnapshot;
  latestRound: RoundScoresPayload | null;
  latestTournamentScoreboard: TournamentScoreboardUpdateMessage | null;
  latestTournamentScoreEvent: TournamentScoreEventMessage | null;
  subscribeToChannel: (channel: string) => void;
  unsubscribeFromChannel: (channel: string) => void;
  subscribeToRoundScores: (roundId: string) => void;
  unsubscribeFromRoundScores: (roundId: string) => void;
  subscribeToTournamentScoreboard: (tournamentId: string) => void;
  unsubscribeFromTournamentScoreboard: (tournamentId: string) => void;
  setDashboardOverviewSubscribed: (subscribed: boolean) => void;
};

type UseDashboardRealtimeOptions = {
  enabled?: boolean;
  allowAnonymous?: boolean;
};

export function useDashboardRealtime(
  options: UseDashboardRealtimeOptions = {},
): UseDashboardRealtimeReturn {
  const enabled = options.enabled ?? true;
  const allowAnonymous = options.allowAnonymous ?? false;
  const [snapshot, setSnapshot] = useState<DashboardRealtimeSnapshot>({});
  const [latestRound, setLatestRound] = useState<RoundScoresPayload | null>(null);
  const [latestTournamentScoreboard, setLatestTournamentScoreboard] = useState<TournamentScoreboardUpdateMessage | null>(null);
  const [latestTournamentScoreEvent, setLatestTournamentScoreEvent] = useState<TournamentScoreEventMessage | null>(null);

  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const shouldReconnectRef = useRef(true);
  const intentionallyClosedSocketsRef = useRef<WeakSet<WebSocket>>(new WeakSet());
  const subscribedChannelsRef = useRef<Set<string>>(new Set());
  const dashboardOverviewSubscribedRef = useRef(false);
  const socketHandlersRef = useRef<WeakMap<WebSocket, SocketEventHandlers>>(new WeakMap());
  const rafRef = useRef<number | null>(null);
  const pendingMessagesRef = useRef<WebSocketMessage[]>([]);
  const lastSectionDigestRef = useRef<Map<string, string>>(new Map());
  const lastSectionAppliedAtRef = useRef<Map<string, number>>(new Map());
  const lastTournamentScoreboardDigestRef = useRef<Map<string, string>>(new Map());
  const lastTournamentScoreboardAppliedAtRef = useRef<Map<string, number>>(new Map());
  const lastTournamentScoreEventSequenceRef = useRef<Map<string, number>>(new Map());

  useEffect(() => {
    if (!enabled) {
      return;
    }
    const url = websocketURL();
    if (!url) {
      console.warn("[DashboardRealtime] NEXT_PUBLIC_WS_URL missing, skipping websocket connection");
      return;
    }
    shouldReconnectRef.current = true;

    const flushPendingMessages = () => {
      rafRef.current = null;
      if (!pendingMessagesRef.current.length) {
        return;
      }
      const batch = pendingMessagesRef.current.splice(0, pendingMessagesRef.current.length);
      batch.forEach((message) => {
        handleMessage(message);
      });
    };

    const enqueueMessage = (message: WebSocketMessage) => {
      pendingMessagesRef.current.push(message);
      if (typeof window === "undefined") {
        flushPendingMessages();
        return;
      }
      if (rafRef.current !== null) {
        return;
      }
      rafRef.current = window.requestAnimationFrame(flushPendingMessages);
    };

    const detachSocketListeners = (socket: WebSocket | null) => {
      if (!socket) return;
      const handlers = socketHandlersRef.current.get(socket);
      if (!handlers) return;
      socket.removeEventListener("open", handlers.open);
      socket.removeEventListener("message", handlers.message);
      socket.removeEventListener("close", handlers.close);
      socket.removeEventListener("error", handlers.error);
      socketHandlersRef.current.delete(socket);
    };

    const cleanupSocket = (options?: { forceClose?: boolean }) => {
      const socket = socketRef.current;
      if (!socket) return;
      detachSocketListeners(socket);
      if (options?.forceClose) {
        if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
          intentionallyClosedSocketsRef.current.add(socket);
          socket.close();
        }
      }
      socketRef.current = null;
    };

    const connect = () => {
      // The socket is signed in by the HttpOnly session cookie; the cached
      // account cookie says whether we're signed in.
      const hasToken = Boolean(Cookies.get(COOKIE_KEYS.ACCOUNT));
      if (!hasToken && !allowAnonymous) {
        console.warn("[DashboardRealtime] Not signed in, skipping websocket connection");
        return;
      }

      try {
        if (reconnectTimerRef.current) {
          clearTimeout(reconnectTimerRef.current);
          reconnectTimerRef.current = null;
        }
        cleanupSocket({ forceClose: true });
        const ws = new WebSocket(String(url));
        socketRef.current = ws;

        const handlers: SocketEventHandlers = {
          open: () => {
            console.info("[DashboardRealtime] Connected");
            if (hasToken) {
              if (dashboardOverviewSubscribedRef.current) {
                ws.send(JSON.stringify({ type: "subscribe", channel: "dashboard:overview" }));
              } else {
                ws.send(JSON.stringify({ type: "unsubscribe", channel: "dashboard:overview" }));
              }
            }
            subscribedChannelsRef.current.forEach((channel) => {
              ws.send(JSON.stringify({ type: "subscribe", channel }));
            });
          },
          message: (event: MessageEvent) => {
            try {
              const parsed: WebSocketMessage = JSON.parse(event.data);
              enqueueMessage(parsed);
            } catch (error) {
              console.error("[DashboardRealtime] Failed to parse websocket payload", error, event.data);
            }
          },
          close: (event: CloseEvent) => {
            console.warn("[DashboardRealtime] Connection closed", event.code, event.reason);
            detachSocketListeners(ws);
            if (socketRef.current === ws) {
              socketRef.current = null;
            }
            if (intentionallyClosedSocketsRef.current.has(ws)) {
              intentionallyClosedSocketsRef.current.delete(ws);
              return;
            }
            if (!shouldReconnectRef.current) {
              return;
            }
            if (reconnectTimerRef.current) {
              clearTimeout(reconnectTimerRef.current);
            }
            reconnectTimerRef.current = setTimeout(connect, 4000);
          },
          error: (error: Event) => {
            console.error("[DashboardRealtime] Websocket error", error);
            ws.close();
          },
        };

        socketHandlersRef.current.set(ws, handlers);
        ws.addEventListener("open", handlers.open);
        ws.addEventListener("message", handlers.message);
        ws.addEventListener("close", handlers.close);
        ws.addEventListener("error", handlers.error);
      } catch (error) {
        console.error("[DashboardRealtime] Failed to open websocket", error);
      }
    };

    const handleMessage = (message: WebSocketMessage) => {
      if (!message || typeof message !== "object" || typeof (message as { type?: unknown }).type !== "string") {
        return;
      }

      switch ((message as { type: string }).type) {
        case "dashboard_section_update": {
          if (!dashboardOverviewSubscribedRef.current) {
            return;
          }
          const { section, data } = message as DashboardSectionUpdateMessage;
          applySectionUpdate(section, data);
          if (section === "round_scores") {
            const payload = normalizeRoundScoresPayload(data);
            if (payload) {
              setLatestRound(payload);
            }
          }
          return;
        }
        case "dashboard_update": {
          if (!dashboardOverviewSubscribedRef.current) {
            return;
          }
          const updateMessage = message as DashboardUpdateMessage;
          const sections = Array.isArray(updateMessage.sections) ? updateMessage.sections : [];
          setSnapshot((previous) => {
            const next: DashboardRealtimeSnapshot = { ...previous };

            sections.forEach((sectionKey) => {
              const payload = updateMessage.data?.[sectionKey];
              applySectionUpdateToSnapshot(next, sectionKey, payload);

              if (sectionKey === "round_scores") {
                const payloadRound = normalizeRoundScoresPayload(payload);
                if (payloadRound) {
                  setLatestRound(payloadRound);
                }
              }
            });

            return next;
          });
          return;
        }
        case "round_scores_update": {
          const roundMessage = message as DashboardRoundScoresMessage;
          if (roundMessage.round && subscribedChannelsRef.current.has(`round:${roundMessage.roundId}:scores`)) {
            console.debug("[DashboardRealtime] round_scores_update", {
              roundId: roundMessage.roundId,
              name: roundMessage.round.name,
              participants: roundMessage.round.participants?.length ?? 0,
              raw: roundMessage,
            });
            setLatestRound(roundMessage.round);
          }
          return;
        }
        case "tournament_scoreboard_update": {
          const tournamentMessage = message as TournamentScoreboardUpdateMessage;
          const channelScoreboard = `tournament:${tournamentMessage.tournamentId}:scoreboard`;
          const channelScoreEvents = `tournament:${tournamentMessage.tournamentId}:score_events`;
          // Be liberal: some backends may emit `tournament_scoreboard_update` on the `score_events`
          // channel even though the type name implies `:scoreboard`.
          if (
            !subscribedChannelsRef.current.has(channelScoreboard) &&
            !subscribedChannelsRef.current.has(channelScoreEvents)
          ) {
            return;
          }
          const now = typeof window !== "undefined" ? window.performance.now() : Date.now();
          let digest = "";
          try {
            digest = JSON.stringify(tournamentMessage.scoreboard);
          } catch {
            digest = String(tournamentMessage.scoreboard);
          }
          const lastDigest = lastTournamentScoreboardDigestRef.current.get(tournamentMessage.tournamentId);
          const lastAppliedAt =
            lastTournamentScoreboardAppliedAtRef.current.get(tournamentMessage.tournamentId) ?? 0;
          if (lastDigest === digest && now - lastAppliedAt < 1200) {
            return;
          }
          lastTournamentScoreboardDigestRef.current.set(tournamentMessage.tournamentId, digest);
          lastTournamentScoreboardAppliedAtRef.current.set(tournamentMessage.tournamentId, now);
          setLatestTournamentScoreboard(tournamentMessage);
          return;
        }
        case "tournament_score_event": {
          const eventMessage = message as TournamentScoreEventMessage;
          const tournamentId = eventMessage.event?.tournamentId ?? "";
          if (!tournamentId) return;
          if (!subscribedChannelsRef.current.has(`tournament:${tournamentId}:score_events`)) {
            return;
          }

          const seq = typeof eventMessage.sequence === "number" ? eventMessage.sequence : null;
          if (seq !== null) {
            const lastSeq = lastTournamentScoreEventSequenceRef.current.get(tournamentId);
            if (typeof lastSeq === "number" && seq <= lastSeq) {
              return;
            }
            lastTournamentScoreEventSequenceRef.current.set(tournamentId, seq);
          }

          setLatestTournamentScoreEvent(eventMessage);
          return;
        }
        default:
          return;
      }
    };

    const shouldApplySectionUpdate = (sectionKey: string, payload: unknown): boolean => {
      if (sectionKey === "round_scores") return true;

      const now = typeof window !== "undefined" ? window.performance.now() : Date.now();
      const lastAppliedAt = lastSectionAppliedAtRef.current.get(sectionKey) ?? 0;

      let digest = "";
      try {
        digest = JSON.stringify(payload);
      } catch {
        digest = String(payload);
      }

      const lastDigest = lastSectionDigestRef.current.get(sectionKey);
      if (lastDigest === digest && now - lastAppliedAt < 1200) {
        return false;
      }

      lastSectionDigestRef.current.set(sectionKey, digest);
      lastSectionAppliedAtRef.current.set(sectionKey, now);
      return true;
    };

    const applySectionUpdateToSnapshot = (
      snapshotDraft: DashboardRealtimeSnapshot,
      sectionKey: string,
      payload: unknown,
    ) => {
      if (!shouldApplySectionUpdate(sectionKey, payload)) {
        return;
      }

      const section = sectionKey as DashboardSection;

      if (DEBUG_DASHBOARD_REALTIME) {
        console.log("[DashboardRealtime] Applying section update", section, payload);
      }

      switch (section) {
        case "overview": {
          const metricsUpdate = castOverviewMetrics(payload);
          snapshotDraft.metrics = {
            ...(snapshotDraft.metrics ?? {}),
            ...metricsUpdate,
          };
          break;
        }
        case "memberships":
          snapshotDraft.membershipPlans = normalizeMemberships(payload);
          break;
        case "payments":
          snapshotDraft.payments = normalizePayments(payload);
          break;
        case "revenue":
          snapshotDraft.revenue = normalizeRevenue(payload);
          break;
        case "tee_time_utilization":
          snapshotDraft.teeTimeUtilisation = normalizeTeeTimeUtilization(payload);
          break;
        case "player_performance":
          snapshotDraft.playerPerformance = normalizePlayerPerformance(payload);
          break;
        case "handicap_progression":
          snapshotDraft.handicapProgression = normalizeHandicapProgression(payload);
          break;
        case "tournaments":
          snapshotDraft.tournaments = normalizeTournaments(payload);
          break;
        case "rounds":
          snapshotDraft.rounds = normalizeRoundsPayload(payload);
          break;
        case "leaderboards":
          snapshotDraft.leaderboards = normalizeLeaderboardsPayload(payload);
          break;
        case "round_scores": {
          const normalized = normalizeRoundScoresPayload(payload);
          if (normalized) {
            if (DEBUG_DASHBOARD_REALTIME) {
              console.log("[DashboardRealtime] round_scores update payload", normalized);
            }
            setLatestRound(normalized);
          }
          break;
        }
        default:
          break;
      }
    };

    const applySectionUpdate = (sectionKey: string, payload: unknown) => {
      setSnapshot((previous) => {
        const next: DashboardRealtimeSnapshot = { ...previous };
        applySectionUpdateToSnapshot(next, sectionKey, payload);

        return next;
      });
    };

    connect();

    const handleBeforeUnload = () => {
      shouldReconnectRef.current = false;
      cleanupSocket({ forceClose: true });
    };

    if (typeof window !== "undefined") {
      window.addEventListener("beforeunload", handleBeforeUnload);
    }

    const subscribedChannels = subscribedChannelsRef.current;
    return () => {
      shouldReconnectRef.current = false;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (rafRef.current !== null && typeof window !== "undefined") {
        window.cancelAnimationFrame(rafRef.current);
      }
      rafRef.current = null;
      pendingMessagesRef.current = [];
      cleanupSocket({ forceClose: true });
      subscribedChannels.clear();
      dashboardOverviewSubscribedRef.current = false;
      if (typeof window !== "undefined") {
        window.removeEventListener("beforeunload", handleBeforeUnload);
      }
    };
  }, [allowAnonymous, enabled]);

  const setDashboardOverviewSubscribed = useCallback((subscribed: boolean) => {
    dashboardOverviewSubscribedRef.current = subscribed;
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      return;
    }
    socket.send(
      JSON.stringify({
        type: subscribed ? "subscribe" : "unsubscribe",
        channel: "dashboard:overview",
      }),
    );
  }, []);

  const subscribeToChannel = useCallback((channel: string) => {
    if (!enabled || !channel) return;
    if (channel === "dashboard:overview") {
      setDashboardOverviewSubscribed(true);
      return;
    }
    if (subscribedChannelsRef.current.has(channel)) {
      return;
    }
    subscribedChannelsRef.current.add(channel);
    const socket = socketRef.current;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "subscribe", channel }));
    }
  }, [enabled, setDashboardOverviewSubscribed]);

  const unsubscribeFromChannel = useCallback((channel: string) => {
    if (!enabled || !channel) return;
    if (channel === "dashboard:overview") {
      setDashboardOverviewSubscribed(false);
      return;
    }
    if (!subscribedChannelsRef.current.has(channel)) {
      return;
    }
    subscribedChannelsRef.current.delete(channel);
    const socket = socketRef.current;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "unsubscribe", channel }));
    }
  }, [enabled, setDashboardOverviewSubscribed]);

  const subscribeToRoundScores = useCallback((roundId: string) => {
    if (!roundId) return;
    subscribeToChannel(`round:${roundId}:scores`);
  }, [subscribeToChannel]);

  const unsubscribeFromRoundScores = useCallback((roundId: string) => {
    if (!roundId) return;
    unsubscribeFromChannel(`round:${roundId}:scores`);
  }, [unsubscribeFromChannel]);

  const subscribeToTournamentScoreboard = useCallback((tournamentId: string) => {
    if (!tournamentId) return;
    subscribeToChannel(`tournament:${tournamentId}:scoreboard`);
    subscribeToChannel(`tournament:${tournamentId}:score_events`);
  }, [subscribeToChannel]);

  const unsubscribeFromTournamentScoreboard = useCallback((tournamentId: string) => {
    if (!tournamentId) return;
    unsubscribeFromChannel(`tournament:${tournamentId}:scoreboard`);
    unsubscribeFromChannel(`tournament:${tournamentId}:score_events`);
  }, [unsubscribeFromChannel]);

  return {
    snapshot,
    latestRound,
    latestTournamentScoreboard,
    latestTournamentScoreEvent,
    subscribeToChannel,
    unsubscribeFromChannel,
    subscribeToRoundScores,
    unsubscribeFromRoundScores,
    subscribeToTournamentScoreboard,
    unsubscribeFromTournamentScoreboard,
    setDashboardOverviewSubscribed,
  };
}
