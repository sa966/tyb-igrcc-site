import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from '@tanstack/react-query';

import {
  applyClosure,
  bulkUpdateTeeTimePricing,
  cancelBooking,
  collectSeatDifference,
  type CollectSeatDifferenceInput,
  createTeeTime,
  generateTeeTimes,
  getStarterBookings,
  getTeeTime,
  getTeeTimeQuote,
  getTeeTimes,
  starterBook,
  starterCheckIn,
  type TeeTimesListResult,
  updateTeeTime,
} from '@/api/agents/tee-times';
import type {
  ApplyClosureRequest,
  BulkTeeTimePricingRequest,
  CancelBookingRequest,
  GenerateTeeTimesRequest,
  GetStarterBookingsResponse,
  GetTeeTimesParams,
  StarterBooking,
  StarterBookingRequest,
  StarterCheckInRequest,
  TeeTimeRequest,
} from '@/api/schemas/tee-times.schema';

const TEE_TIMES_QUERY_BASE = ['management', 'tee-times'] as const;

export const useTeeTimes = (
  params?: GetTeeTimesParams,
  options?: Omit<UseQueryOptions<TeeTimesListResult>, "queryKey" | "queryFn">,
) => {
  const serialized = params ? JSON.stringify(params) : 'all';

  return useQuery({
    queryKey: [...TEE_TIMES_QUERY_BASE, serialized],
    queryFn: () => getTeeTimes(params),
    select: (result: TeeTimesListResult) => result,
    staleTime: 30_000,
    refetchInterval: 20_000,
    ...options,
  });
};

export const useTeeTime = (id?: string) =>
  useQuery({
    queryKey: [...TEE_TIMES_QUERY_BASE, 'detail', id],
    queryFn: () => getTeeTime(id ?? ''),
    enabled: Boolean(id),
    select: (response) => response.data ?? null,
  });

/** Walk-in price for this golfer, tee time and number of players. */
export const useTeeTimeQuote = (teeTimeId?: string, accountId?: string, players = 1) =>
  useQuery({
    queryKey: [...TEE_TIMES_QUERY_BASE, 'quote', teeTimeId, accountId, players],
    queryFn: () => getTeeTimeQuote(teeTimeId ?? '', accountId ?? '', players),
    enabled: Boolean(teeTimeId && accountId),
    staleTime: 15_000,
  });

export const useCreateTeeTime = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: TeeTimeRequest) => createTeeTime(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE });
    },
  });
};

export const useUpdateTeeTime = (id: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: Partial<TeeTimeRequest>) => updateTeeTime(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE }),
        queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'detail', id] }),
      ]);
    },
  });
};

export const useGenerateTeeTimes = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: GenerateTeeTimesRequest) => generateTeeTimes(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE });
    },
  });
};

/** Cancel any booking from a list (id per call) — staff "Cancel & refund". */
export const useCancelBookingById = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bookingId, payload }: { bookingId: string; payload: CancelBookingRequest }) =>
      cancelBooking(bookingId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE });
    },
  });
};

export const useApplyClosure = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: ApplyClosureRequest) => applyClosure(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE });
    },
  });
};

export const useBulkUpdateTeeTimePricing = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: BulkTeeTimePricingRequest) => bulkUpdateTeeTimePricing(payload),
    onSuccess: async (_result, payload) => {
      if (payload.dry_run) return;
      await queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE });
    },
  });
};

export const useStarterBookTeeTime = (teeTimeId: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: StarterBookingRequest) => starterBook(teeTimeId, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'bookings'] }),
        queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'starter-bookings'] }),
        queryClient.invalidateQueries({ queryKey: TEE_TIMES_QUERY_BASE }),
      ]);
    },
  });
};

export const useStarterBookings = (params?: {
  identifier?: string;
  teeDate?: string;
  checkedIn?: boolean;
}, { refreshWindow = false } = {}) => {
  const identifier = params?.identifier?.trim() || undefined;
  const teeDate = params?.teeDate || undefined;
  const checkedIn = params?.checkedIn;

  return useQuery<StarterBooking[]>({
    queryKey: [
      ...TEE_TIMES_QUERY_BASE,
      'starter-bookings',
      identifier ?? 'none',
      teeDate ?? 'none',
      checkedIn ?? 'any',
    ],
    queryFn: () =>
      getStarterBookings({ identifier, teeDate, checkedIn }).then(
        (response: GetStarterBookingsResponse) => response.data ?? response.bookings ?? [],
      ),
    enabled: Boolean(identifier || teeDate),
    refetchInterval: refreshWindow ? 30_000 : false,
  });
};

export const useCollectSeatDifference = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bookingId, input }: { bookingId: string; input: CollectSeatDifferenceInput }) =>
      collectSeatDifference(bookingId, input),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'starter-bookings'] });
    },
  });
};

export const useStarterCheckIn = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ bookingId, payload }: { bookingId: string; payload: StarterCheckInRequest }) =>
      starterCheckIn(bookingId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [...TEE_TIMES_QUERY_BASE, 'booking', variables.bookingId],
        }),
        queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'bookings'] }),
        queryClient.invalidateQueries({ queryKey: [...TEE_TIMES_QUERY_BASE, 'starter-bookings'] }),
      ]);
    },
  });
};

