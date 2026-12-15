import { z } from "zod";

import { membershipPlanSchema } from "./membership.schema";

export const lookupMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

export const lookupResponseEnvelope = <T extends z.ZodTypeAny>(schema: T) =>
  z.object({
    status_code: z.number().optional(),
    message: z.string().optional(),
    data: z.array(schema).optional(),
    meta: lookupMetaSchema,
  });

export const gameFormatSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  description: z.string().optional().nullable(),
  formatType: z.string().optional().nullable(),
  maxPlayers: z.number().int().optional().nullable(),
  scoringType: z.string().optional().nullable(),
  handicapping: z.boolean().optional().nullable(),
  rules: z.record(z.string(), z.unknown()).optional().nullable(),
  isActive: z.boolean().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
});

export const teeBoxSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  color: z.string().optional().nullable(),
  yardageTotal: z.number().optional().nullable(),
  courseRating: z.number().optional().nullable(),
  slopeRating: z.number().optional().nullable(),
  isDefault: z.boolean().optional().nullable(),
  isActive: z.boolean().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
});

export const membershipPlanLookupSchema = membershipPlanSchema;

export const clubSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  description: z.string().optional().nullable(),
  location: z.string().optional().nullable(),
  websiteUrl: z.string().optional().nullable(),
  contactEmail: z.string().optional().nullable(),
  contactPhone: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
});

export const createClubRequestSchema = z.object({
  name: z.string().min(1),
  description: z.string().optional(),
  location: z.string().optional(),
  websiteUrl: z.string().url().optional(),
  contactEmail: z.string().email().optional(),
  contactPhone: z.string().optional(),
});

export type GameFormat = z.infer<typeof gameFormatSchema>;
export type TeeBox = z.infer<typeof teeBoxSchema>;
export type MembershipPlanLookup = z.infer<typeof membershipPlanLookupSchema>;
export type Club = z.infer<typeof clubSchema>;
export type CreateClubRequest = z.infer<typeof createClubRequestSchema>;

