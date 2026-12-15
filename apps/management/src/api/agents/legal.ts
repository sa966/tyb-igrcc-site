import { z } from "zod";

import { apiClient, publicApiClient } from "../client";

export const LEGAL_SLUGS = ["privacy", "terms", "club_rules"] as const;
export type LegalSlug = (typeof LEGAL_SLUGS)[number];

export const legalDocumentSchema = z.object({
  slug: z.enum(LEGAL_SLUGS),
  title: z.string(),
  url: z.string().nullable().optional(),
  path: z.string(),
  updated_at: z.string().nullable().optional(),
  /** True until staff save the page (placeholder text is being served). */
  is_default: z.boolean(),
  body: z.string().optional(),
});

export type LegalDocument = z.infer<typeof legalDocumentSchema>;

const itemResponse = z.object({ data: legalDocumentSchema });
const listResponse = z.object({ data: z.array(legalDocumentSchema).nullable().optional() });

/** Public read (no auth) — used by the public pages' client-side fallback. */
export const getPublicLegalDocument = async (slug: LegalSlug): Promise<LegalDocument> => {
  const response = await publicApiClient.get(`/legal/${slug}/`);
  return itemResponse.parse(response.data).data;
};

/** Staff: all three pages with their bodies. */
export const getManagedLegalDocuments = async (): Promise<LegalDocument[]> => {
  const response = await apiClient.get("/legal/manage/");
  return listResponse.parse(response.data).data ?? [];
};

export const updateLegalDocument = async (
  slug: LegalSlug,
  input: { title: string; body: string },
): Promise<LegalDocument> => {
  const response = await apiClient.put(`/legal/manage/${slug}/`, input);
  return itemResponse.parse(response.data).data;
};
