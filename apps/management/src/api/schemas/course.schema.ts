import { z } from "zod";

const paginationSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

const toNumber = (value: unknown): number | null => {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim().length > 0) {
    const parsed = Number(value);
    if (!Number.isNaN(parsed)) return parsed;
  }
  return null;
};

const holeRawSchema = z
  .object({
    id: z.string().uuid(),
    name: z.string(),
    description: z.string().optional().nullable(),
    holeNumber: z.union([z.number(), z.string()]).optional(),
    hole_number: z.union([z.number(), z.string()]).optional(),
    par: z.union([z.number(), z.string()]).optional().nullable(),
    strokeIndex: z.union([z.number(), z.string()]).optional().nullable(),
    stroke_index: z.union([z.number(), z.string()]).optional().nullable(),
    yardage: z.union([z.number(), z.string()]).optional().nullable(),
    meters: z.union([z.number(), z.string()]).optional().nullable(),
    yards: z.union([z.number(), z.string()]).optional().nullable(),
    isActive: z.boolean().optional().nullable(),
    is_active: z.boolean().optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
    updatedAt: z.string().optional().nullable(),
    updated_at: z.string().optional().nullable(),
  })
  .passthrough();

export const holeSchema = holeRawSchema.transform((hole) => ({
  id: hole.id,
  name: hole.name,
  description: hole.description ?? null,
  holeNumber: toNumber(hole.holeNumber ?? hole.hole_number),
  par: toNumber(hole.par),
  strokeIndex: toNumber(hole.strokeIndex ?? hole.stroke_index),
  yardage: toNumber(hole.yardage ?? hole.yards ?? hole.meters),
  isActive: hole.isActive ?? hole.is_active ?? true,
  createdAt: hole.createdAt ?? hole.created_at ?? null,
  updatedAt: hole.updatedAt ?? hole.updated_at ?? null,
}));

const holeRequestBaseSchema = z.object({
  name: z.string().min(1),
  description: z.string().optional(),
  holeNumber: z.number().int().positive().optional(),
  hole_number: z.number().int().positive().optional(),
  par: z.number().int().positive().max(10).optional(),
  strokeIndex: z.number().int().positive().optional(),
  stroke_index: z.number().int().positive().optional(),
  yardage: z.number().int().positive().optional(),
  meters: z.number().int().positive().optional(),
  yards: z.number().int().positive().optional(),
  isActive: z.boolean().optional(),
  is_active: z.boolean().optional(),
});

type HoleRequestPayload = z.infer<ReturnType<typeof holeRequestBaseSchema.partial>>;

const normalizeHoleRequest = (payload: HoleRequestPayload) => {
  const body: Record<string, unknown> = {
    name: payload.name,
  };

  if (payload.description) body.description = payload.description;
  if (payload.holeNumber ?? payload.hole_number) {
    body.hole_number = payload.holeNumber ?? payload.hole_number;
  }
  if (payload.par !== undefined) body.par = payload.par;
  if (payload.strokeIndex ?? payload.stroke_index) {
    body.stroke_index = payload.strokeIndex ?? payload.stroke_index;
  }
  if (payload.yardage ?? payload.meters ?? payload.yards) {
    body.meters = payload.yardage ?? payload.meters ?? payload.yards;
  }
  if (typeof (payload.isActive ?? payload.is_active) === "boolean") {
    body.is_active = payload.isActive ?? payload.is_active;
  }

  return body;
};

export const createHoleRequestSchema = holeRequestBaseSchema.transform(normalizeHoleRequest);
export const updateHoleRequestSchema = holeRequestBaseSchema.partial().transform(normalizeHoleRequest);

export const listHolesParamsSchema = z.object({
  search: z.string().optional(),
  isActive: z.boolean().optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
});

export const listHolesResponseSchema = z.object({
  data: z.array(holeSchema).optional(),
  holes: z.array(holeSchema).optional(),
  meta: paginationSchema,
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
});

export const holeResponseSchema = z.object({
  data: holeSchema.optional(),
  hole: holeSchema.optional(),
});

const teeBoxHoleRawSchema = z
  .object({
    holeId: z.string().uuid().optional(),
    hole_id: z.string().uuid().optional(),
    meters: z.union([z.number(), z.string()]).optional().nullable(),
    yards: z.union([z.number(), z.string()]).optional().nullable(),
    par: z.union([z.number(), z.string()]).optional().nullable(),
    strokeIndex: z.union([z.number(), z.string()]).optional().nullable(),
    stroke_index: z.union([z.number(), z.string()]).optional().nullable(),
  })
  .passthrough();

export const teeBoxHoleSchema = teeBoxHoleRawSchema.transform((hole) => ({
  holeId: hole.holeId ?? hole.hole_id ?? "",
  meters: toNumber(hole.meters ?? hole.yards) ?? null,
  yards: toNumber(hole.yards ?? hole.meters) ?? null,
  par: toNumber(hole.par),
  strokeIndex: toNumber(hole.strokeIndex ?? hole.stroke_index),
}));

const teeBoxRawSchema = z
  .object({
    id: z.string().uuid(),
    name: z.string(),
    color: z.string().optional().nullable(),
    courseRating: z.union([z.number(), z.string()]).optional().nullable(),
    course_rating: z.union([z.number(), z.string()]).optional().nullable(),
    slopeRating: z.union([z.number(), z.string()]).optional().nullable(),
    slope_rating: z.union([z.number(), z.string()]).optional().nullable(),
    isDefault: z.boolean().optional().nullable(),
    is_default: z.boolean().optional().nullable(),
    isActive: z.boolean().optional().nullable(),
    is_active: z.boolean().optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
    updatedAt: z.string().optional().nullable(),
    updated_at: z.string().optional().nullable(),
    holes: z.array(teeBoxHoleRawSchema).optional(),
  })
  .passthrough();

export const teeBoxSchema = teeBoxRawSchema.transform((teeBox) => ({
  id: teeBox.id,
  name: teeBox.name,
  color: teeBox.color ?? null,
  courseRating: toNumber(teeBox.courseRating ?? teeBox.course_rating),
  slopeRating: toNumber(teeBox.slopeRating ?? teeBox.slope_rating),
  isDefault: teeBox.isDefault ?? teeBox.is_default ?? false,
  isActive: teeBox.isActive ?? teeBox.is_active ?? true,
  createdAt: teeBox.createdAt ?? teeBox.created_at ?? null,
  updatedAt: teeBox.updatedAt ?? teeBox.updated_at ?? null,
  holes: (teeBox.holes ?? []).map((hole) => teeBoxHoleSchema.parse(hole)),
}));

const teeBoxRequestBaseSchema = z.object({
  name: z.string().min(1),
  color: z.string().optional(),
  courseRating: z.number().optional(),
  slopeRating: z.number().optional(),
  isDefault: z.boolean().optional(),
  isActive: z.boolean().optional(),
  holes: z
    .array(
      z.object({
        holeId: z.string().uuid(),
        meters: z.number().optional(),
        yards: z.number().optional(),
        par: z.number().optional(),
        strokeIndex: z.number().optional(),
      }),
    )
    .optional(),
});

type TeeBoxRequestPayload = z.infer<ReturnType<typeof teeBoxRequestBaseSchema.partial>>;

const normalizeTeeBoxRequest = (payload: TeeBoxRequestPayload) => {
  const body: Record<string, unknown> = {
    name: payload.name,
  };
  if (payload.color) body.color = payload.color;
  if (payload.courseRating !== undefined) body.course_rating = payload.courseRating;
  if (payload.slopeRating !== undefined) body.slope_rating = payload.slopeRating;
  if (typeof payload.isDefault === "boolean") body.is_default = payload.isDefault;
  if (typeof payload.isActive === "boolean") body.is_active = payload.isActive;
  if (payload.holes?.length) {
    body.holes = payload.holes.map((hole) => ({
      hole_id: hole.holeId,
      meters: hole.meters ?? hole.yards,
      yards: hole.yards ?? hole.meters,
      par: hole.par,
      stroke_index: hole.strokeIndex,
    }));
  }
  return body;
};

export const createTeeBoxRequestSchema = teeBoxRequestBaseSchema.transform(normalizeTeeBoxRequest);
export const updateTeeBoxRequestSchema = teeBoxRequestBaseSchema
  .partial()
  .transform(normalizeTeeBoxRequest);

export const listTeeBoxesParamsSchema = z.object({
  search: z.string().optional(),
  isActive: z.boolean().optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
});

export const listTeeBoxesResponseSchema = z.object({
  data: z.array(teeBoxSchema).optional(),
  teeBoxes: z.array(teeBoxSchema).optional(),
  meta: paginationSchema,
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
});

export const teeBoxResponseSchema = z.object({
  data: teeBoxSchema.optional(),
  teeBox: teeBoxSchema.optional(),
});

export const deleteResourceResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
});

export type Hole = z.infer<typeof holeSchema>;
export type TeeBox = z.infer<typeof teeBoxSchema>;
export type TeeBoxHole = z.infer<typeof teeBoxHoleSchema>;
export type ListHolesParams = z.infer<typeof listHolesParamsSchema>;
export type ListTeeBoxesParams = z.infer<typeof listTeeBoxesParamsSchema>;

