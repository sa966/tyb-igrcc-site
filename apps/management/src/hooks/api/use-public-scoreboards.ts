import { useQuery } from "@tanstack/react-query";

import { listPublicScoreboardsAll } from "@/api/agents/scoreboard";
import type { PublicScoreboardListEnvelope } from "@/api/schemas/scoreboard.schema";

const PUBLIC_SCOREBOARDS_QUERY_BASE = ["public", "tournament-scoreboards", "all"] as const;

export const usePublicScoreboardsAll = () =>
  useQuery({
    queryKey: [...PUBLIC_SCOREBOARDS_QUERY_BASE],
    queryFn: () => listPublicScoreboardsAll(),
    select: (response: PublicScoreboardListEnvelope) => ({
      items: response.data ?? [],
      meta: response.meta,
    }),
  });

