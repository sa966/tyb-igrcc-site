import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getManagedLegalDocuments,
  getPublicLegalDocument,
  updateLegalDocument,
  type LegalDocument,
  type LegalSlug,
} from "@/api/agents/legal";

const QUERY_BASE = ["management", "legal"] as const;

export const useManagedLegalDocuments = () =>
  useQuery({ queryKey: [...QUERY_BASE], queryFn: getManagedLegalDocuments });

export const usePublicLegalDocument = (slug: LegalSlug, enabled = true) =>
  useQuery({ queryKey: ["public", "legal", slug], queryFn: () => getPublicLegalDocument(slug), enabled });

export const useUpdateLegalDocument = () => {
  const queryClient = useQueryClient();
  return useMutation<LegalDocument, Error, { slug: LegalSlug; title: string; body: string }>({
    mutationFn: ({ slug, title, body }) => updateLegalDocument(slug, { title, body }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: QUERY_BASE });
    },
  });
};
