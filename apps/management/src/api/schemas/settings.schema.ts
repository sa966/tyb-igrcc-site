import { z } from 'zod';

const jsonValueSchema: z.ZodType<unknown> = z.lazy(() =>
  z.union([
    z.string(),
    z.number(),
    z.boolean(),
    z.null(),
    z.record(z.string(), jsonValueSchema),
    z.array(jsonValueSchema),
  ]),
);

export const settingRecordSchema = z.object({
  id: z.string().uuid().optional(),
  entity_type: z.string().optional(),
  entityType: z.string().optional(),
  entity_id: z.union([z.string(), z.null()]).optional(),
  entityId: z.union([z.string(), z.null()]).optional(),
  category: z.string(),
  setting_key: z.string().optional(),
  settingKey: z.string().optional(),
  setting_value: jsonValueSchema.optional(),
  settingValue: jsonValueSchema.optional(),
  description: z.string().optional().nullable(),
  is_public: z.boolean().optional(),
  isPublic: z.boolean().optional(),
  created_at: z.string().optional(),
  updated_at: z.string().optional(),
  createdAt: z.string().optional(),
  updatedAt: z.string().optional(),
});

export const getSettingsParamsSchema = z.object({
  category: z.string().optional(),
  entityType: z.string().optional(),
  entity_id: z.string().optional(),
  entityId: z.string().optional(),
  settingKey: z.string().optional(),
});

export const getSettingsResponseSchema = z.object({
  data: z.array(settingRecordSchema).optional(),
  settings: z.array(settingRecordSchema).optional(),
});

export const upsertSettingRequestSchema = z.object({
  entityType: z.string().optional(),
  entityId: z.string().optional().nullable(),
  category: z.string(),
  settingKey: z.string(),
  settingValue: jsonValueSchema,
  description: z.string().optional().nullable(),
  isPublic: z.boolean().optional(),
});

export const upsertSettingResponseSchema = z.object({
  data: settingRecordSchema.partial().optional(),
  message: z.string().optional(),
});

export type SettingRecord = z.infer<typeof settingRecordSchema>;
export type Setting = {
  id?: string;
  entityType?: string;
  entityId?: string | null;
  category: string;
  settingKey: string;
  settingValue: unknown;
  description?: string | null;
  isPublic?: boolean;
  createdAt?: string;
  updatedAt?: string;
};

export type GetSettingsParams = z.infer<typeof getSettingsParamsSchema>;
export type UpsertSettingRequest = z.infer<typeof upsertSettingRequestSchema>;


