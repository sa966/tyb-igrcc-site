import { apiClient } from "../client";

import {
  createClubRequestSchema,
  clubSchema,
  gameFormatSchema,
  lookupResponseEnvelope,
  membershipPlanLookupSchema,
  teeBoxSchema,
  type Club,
  type GameFormat,
  type MembershipPlanLookup,
  type TeeBox,
  type CreateClubRequest,
} from "../schemas/lookup.schema";

const LOOKUP_ENDPOINTS = {
  game_formats: "/game_formats",
  tee_boxes: "/tee_boxes",
  membership_plans: "/membership_plans",
  clubs: "/clubs",
} as const;

const LOOKUP_SCHEMAS = {
  game_formats: lookupResponseEnvelope(gameFormatSchema),
  tee_boxes: lookupResponseEnvelope(teeBoxSchema),
  membership_plans: lookupResponseEnvelope(membershipPlanLookupSchema),
  clubs: lookupResponseEnvelope(clubSchema),
} as const;

export type LookupResource = keyof typeof LOOKUP_ENDPOINTS;

type LookupResult<T extends LookupResource> = T extends "game_formats"
  ? GameFormat
  : T extends "tee_boxes"
  ? TeeBox
  : T extends "membership_plans"
  ? MembershipPlanLookup
  : T extends "clubs"
  ? Club
  : never;

type LookupResponse<T extends LookupResource> = {
  items: LookupResult<T>[];
  meta: {
    page?: number;
    pageSize?: number;
    total?: number;
    totalPages?: number;
  };
  raw: unknown;
};

export const getLookup = async <T extends LookupResource>(
  resource: T,
  params?: Record<string, unknown>,
): Promise<LookupResponse<T>> => {
  const endpoint = LOOKUP_ENDPOINTS[resource];
  const schema = LOOKUP_SCHEMAS[resource];

  const response = await apiClient.get(endpoint, { params });
  const parsed = schema.parse(response.data);

  const items = Array.isArray(parsed.data) ? (parsed.data as LookupResult<T>[]) : [];

  return {
    items,
    meta: parsed.meta ?? {},
    raw: parsed,
  };
};

export const createClub = async (payload: CreateClubRequest): Promise<Club> => {
  const body = createClubRequestSchema.parse(payload);
  const response = await apiClient.post("/clubs", body);
  return clubSchema.parse(response.data?.data ?? response.data);
};

export const getClubs = async (params?: Record<string, unknown>) =>
  getLookup("clubs", params);

