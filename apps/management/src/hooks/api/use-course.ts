import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createHole,
  createTeeBox,
  deleteHole,
  deleteTeeBox,
  listHoles,
  listTeeBoxes,
  updateHole,
  updateTeeBox,
} from "@/api/agents/course";
import type { ListHolesParams, ListTeeBoxesParams } from "@/api/schemas/course.schema";

const COURSE_QUERY_KEY = ["management", "course"] as const;

export const useHoles = (params?: ListHolesParams) => {
  const serialized = params ? JSON.stringify(params) : "default";
  return useQuery({
    queryKey: [...COURSE_QUERY_KEY, "holes", serialized],
    queryFn: () => listHoles(params),
  });
};

export const useCreateHole = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createHole,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "holes"] });
    },
  });
};

export const useUpdateHole = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ holeId, payload }: { holeId: string; payload: Record<string, unknown> }) =>
      updateHole(holeId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "holes"] }),
        queryClient.invalidateQueries({
          queryKey: [...COURSE_QUERY_KEY, "hole", variables.holeId],
        }),
      ]);
    },
  });
};

export const useDeleteHole = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteHole,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "holes"] });
    },
  });
};

export const useTeeBoxes = (params?: ListTeeBoxesParams) => {
  const serialized = params ? JSON.stringify(params) : "default";
  return useQuery({
    queryKey: [...COURSE_QUERY_KEY, "tee-boxes", serialized],
    queryFn: () => listTeeBoxes(params),
  });
};

export const useCreateTeeBox = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createTeeBox,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "tee-boxes"] });
    },
  });
};

export const useUpdateTeeBox = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ teeBoxId, payload }: { teeBoxId: string; payload: Record<string, unknown> }) =>
      updateTeeBox(teeBoxId, payload),
    onSuccess: async (_data, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "tee-boxes"] }),
        queryClient.invalidateQueries({
          queryKey: [...COURSE_QUERY_KEY, "tee-box", variables.teeBoxId],
        }),
      ]);
    },
  });
};

export const useDeleteTeeBox = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteTeeBox,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...COURSE_QUERY_KEY, "tee-boxes"] });
    },
  });
};

