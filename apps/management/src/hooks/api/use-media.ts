import { useMutation, useQueryClient } from "@tanstack/react-query";

import { uploadMedia, type UploadMediaPayload } from "@/api/agents/media";

const MEDIA_QUERY_KEY = ["management", "media"] as const;

export const useUploadMedia = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UploadMediaPayload) => uploadMedia(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: MEDIA_QUERY_KEY });
    },
  });
};