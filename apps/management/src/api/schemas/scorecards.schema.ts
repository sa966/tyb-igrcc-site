import { z } from "zod";

const paginationMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

const scorecardHoleEntrySchema = z
  .object({
    id: z.string().optional(),
    holeId: z.string().optional(),
    hole_id: z.string().optional(),
    holeNumber: z.union([z.number(), z.string()]).optional().nullable(),
    par: z.union([z.number(), z.string()]).optional().nullable(),
    strokeIndex: z.union([z.number(), z.string()]).optional().nullable(),
    yardage: z.union([z.number(), z.string()]).optional().nullable(),
    metresGents: z.union([z.number(), z.string()]).optional().nullable(),
    metresLadies: z.union([z.number(), z.string()]).optional().nullable(),
    hole_number: z.union([z.number(), z.string()]).optional().nullable(),
    stroke_index: z.union([z.number(), z.string()]).optional().nullable(),
    metres_gents: z.union([z.number(), z.string()]).optional().nullable(),
    metres_ladies: z.union([z.number(), z.string()]).optional().nullable(),
    teeBoxes: z.array(z.any()).optional(), // Accept array of strings or objects
    tee_boxes: z.array(z.any()).optional(),
  })
  .passthrough();

export const scorecardHoleSchema = scorecardHoleEntrySchema.transform((hole) => ({
  id: hole.id,
  holeId: hole.holeId ?? hole.hole_id ?? "",
  holeNumber: hole.holeNumber ?? hole.hole_number,
  par: hole.par,
  strokeIndex: hole.strokeIndex ?? hole.stroke_index,
  yardage: hole.yardage,
  metresGents: hole.metresGents ?? hole.metres_gents,
  metresLadies: hole.metresLadies ?? hole.metres_ladies,
  teeBoxes: hole.teeBoxes ?? hole.tee_boxes ?? [],
}));

const scorecardRawSchema = z
  .object({
    id: z.string(),
    name: z.string().optional(),
    description: z.string().optional().nullable(),
    holeType: z.string().optional().nullable(),
    hole_type: z.string().optional().nullable(),
    holeCount: z.number().optional().nullable(),
    hole_count: z.number().optional().nullable(),
    isDefault: z.boolean().optional(),
    is_default: z.boolean().optional(),
    isActive: z.boolean().optional(),
    is_active: z.boolean().optional(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
    updatedAt: z.string().optional().nullable(),
    updated_at: z.string().optional().nullable(),
    holes: z.array(scorecardHoleEntrySchema).optional(),
  })
  .passthrough();

export const scorecardSchema = scorecardRawSchema.transform((card) => ({
  id: card.id,
  name: card.name ?? "",
  description: card.description ?? null,
  holeType: card.holeType ?? card.hole_type ?? null,
  holeCount: card.holeCount ?? card.hole_count ?? null,
  isDefault: card.isDefault ?? card.is_default ?? false,
  isActive: card.isActive ?? card.is_active ?? true,
  createdAt: card.createdAt ?? card.created_at ?? null,
  updatedAt: card.updatedAt ?? card.updated_at ?? null,
  holes: (card.holes ?? []).map((hole) => {
    const parsed = scorecardHoleSchema.safeParse(hole);
    return parsed.success ? parsed.data : hole; // Fallback to original if parsing fails
  }),
  totals: (card as Record<string, unknown>).totals ?? null, // Preserve totals field if present
}));

export const listScorecardsParamsSchema = z.object({
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
  search: z.string().optional(),
  isActive: z.boolean().optional(),
});

export const listScorecardsResponseSchema = z.object({
  data: z.array(scorecardSchema).optional(),
  scorecards: z.array(scorecardSchema).optional(),
  meta: paginationMetaSchema,
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
});

export const createScorecardRequestSchema = z.object({
  name: z.string().min(1),
  description: z.string().optional(),
  holeType: z.string().min(1),
  holeCount: z.number().int().positive(),
  isDefault: z.boolean().optional(),
  isActive: z.boolean().optional(),
  holes: z
    .array(
      z.object({
        holeId: z.string().uuid(),
        teeBoxes: z.array(z.string().uuid()).optional(),
      }),
    )
    .min(1),
});

export const updateScorecardRequestSchema = createScorecardRequestSchema.partial();

export const basicScorecardActionResponseSchema = z.object({
  message: z.string().optional(),
  status_code: z.number().optional(),
  data: scorecardSchema.optional(),
});

export type Scorecard = z.infer<typeof scorecardSchema>;
export type ScorecardHole = z.infer<typeof scorecardHoleSchema>;
export type ListScorecardsParams = z.infer<typeof listScorecardsParamsSchema>;
export type CreateScorecardRequest = z.input<typeof createScorecardRequestSchema>;
export type UpdateScorecardRequest = z.input<typeof updateScorecardRequestSchema>;
