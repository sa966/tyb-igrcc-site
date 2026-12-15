import { z } from "zod";

const paginationMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

const mediaRawSchema = z
  .object({
    id: z.string().optional(),
    url: z.string().optional(),
    file_url: z.string().optional(),
    thumbnailUrl: z.string().optional().nullable(),
    thumbnail_url: z.string().optional().nullable(),
    caption: z.string().optional().nullable(),
    altText: z.string().optional().nullable(),
    alt_text: z.string().optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
    updatedAt: z.string().optional().nullable(),
    updated_at: z.string().optional().nullable(),
    metadata: z.union([z.record(z.string(), z.any()), z.string()]).optional().nullable(),
  })
  .passthrough();

const parseMetadata = (value: unknown) => {
  if (!value) return undefined;
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value);
      return typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : undefined;
    } catch {
      return undefined;
    }
  }
  if (typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return undefined;
};

export const mediaItemSchema = mediaRawSchema.transform((item) => ({
  id: item.id ?? "",
  url: item.url ?? item.file_url ?? "",
  thumbnailUrl: item.thumbnailUrl ?? item.thumbnail_url ?? null,
  caption: item.caption ?? null,
  altText: item.altText ?? item.alt_text ?? null,
  metadata: parseMetadata(item.metadata),
  createdAt: item.createdAt ?? item.created_at ?? null,
  updatedAt: item.updatedAt ?? item.updated_at ?? null,
}));

export const uploadMediaResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: z.array(mediaItemSchema).or(mediaItemSchema).optional(),
});

export const getMediaResponseSchema = z.object({
  data: z.array(mediaItemSchema).optional(),
  media: z.array(mediaItemSchema).optional(),
  meta: paginationMetaSchema,
});

export type MediaItem = z.infer<typeof mediaItemSchema>;