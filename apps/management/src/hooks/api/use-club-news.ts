import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  approveClubNews,
  cancelClubNewsEvent,
  createClubNews,
  deleteClubNews,
  getClubNews,
  listClubNews,
  listClubNewsAttendees,
  publishClubNews,
  scheduleClubNews,
  unpublishClubNews,
  unscheduleClubNews,
  updateClubNews,
  type ClubNewsInput,
  type ClubNewsListParams,
} from "@/api/agents/club-news";

const NEWS_KEY = ["management", "club-news"] as const;

export const useClubNewsList = (params: ClubNewsListParams = {}) =>
  useQuery({ queryKey: [...NEWS_KEY, "list", params], queryFn: () => listClubNews(params) });

export const useClubNewsItem = (id?: string) =>
  useQuery({
    queryKey: [...NEWS_KEY, "item", id],
    queryFn: () => getClubNews(id ?? ""),
    enabled: Boolean(id),
  });

export const useClubNewsAttendees = (id?: string) =>
  useQuery({
    queryKey: [...NEWS_KEY, "attendees", id],
    queryFn: () => listClubNewsAttendees(id ?? ""),
    enabled: Boolean(id),
  });

/** Every mutation invalidates the whole club-news cache (list, item, attendees). */
function useNewsMutation<TArgs, TResult>(fn: (args: TArgs) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: NEWS_KEY }),
  });
}

export const useSaveClubNews = () =>
  useNewsMutation(({ id, payload }: { id?: string; payload: ClubNewsInput }) =>
    id ? updateClubNews(id, payload) : createClubNews(payload),
  );

export const useDeleteClubNews = () => useNewsMutation((id: string) => deleteClubNews(id));

export const usePublishClubNews = () =>
  useNewsMutation(({ id, sendPush }: { id: string; sendPush: boolean }) => publishClubNews(id, sendPush));

export const useScheduleClubNews = () =>
  useNewsMutation(({ id, publishAt }: { id: string; publishAt: string }) => scheduleClubNews(id, publishAt));

export const useApproveClubNews = () => useNewsMutation((id: string) => approveClubNews(id));

export const useUnscheduleClubNews = () => useNewsMutation((id: string) => unscheduleClubNews(id));

export const useUnpublishClubNews = () => useNewsMutation((id: string) => unpublishClubNews(id));

export const useCancelClubNewsEvent = () =>
  useNewsMutation(({ id, reason }: { id: string; reason: string | null }) => cancelClubNewsEvent(id, reason));
