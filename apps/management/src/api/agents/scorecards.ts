import { apiClient } from "../client";
import {
  basicScorecardActionResponseSchema,
  createScorecardRequestSchema,
  listScorecardsParamsSchema,
  listScorecardsResponseSchema,
  scorecardSchema,
  updateScorecardRequestSchema,
  type CreateScorecardRequest,
  type ListScorecardsParams,
  type Scorecard,
  type UpdateScorecardRequest,
} from "../schemas/scorecards.schema";

const buildQuery = (params?: ListScorecardsParams) => {
  if (!params) return "";
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      searchParams.set(key, String(value));
    }
  });
  const query = searchParams.toString();
  return query ? `?${query}` : "";
};

export const listScorecards = async (params?: ListScorecardsParams): Promise<{
  items: Scorecard[];
  total: number;
  page: number;
  pageSize: number;
}> => {
  const validatedParams = params ? listScorecardsParamsSchema.parse(params) : undefined;
  const response = await apiClient.get(`/scorecards${buildQuery(validatedParams)}`);
  
  // Handle envelope structure: {status_code, message, data, meta}
  // Restructure to match schema: {data, meta, total, page, pageSize}
  const responseData = response.data?.data 
    ? {
        data: response.data.data,
        meta: response.data.meta,
        total: response.data.meta?.total,
        page: response.data.meta?.page,
        pageSize: response.data.meta?.pageSize,
      }
    : response.data;
    
  const parsed = listScorecardsResponseSchema.parse(responseData);
  const items = parsed.data ?? parsed.scorecards ?? [];

  // Handle both snake_case and camelCase in meta
  const meta = parsed.meta;
  const total = parsed.total ?? meta?.total ?? items.length;
  const page = parsed.page ?? meta?.page ?? validatedParams?.page ?? 1;
  const metaRecord = meta as Record<string, unknown> | undefined;
  const pageSize = parsed.pageSize ?? meta?.pageSize ?? (metaRecord?.page_size as number | undefined) ?? validatedParams?.pageSize ?? items.length;

  return {
    items,
    total,
    page,
    pageSize,
  };
};

export const getScorecard = async (scorecardId: string): Promise<Scorecard> => {
  const response = await apiClient.get(`/scorecards/${scorecardId}`);
  return scorecardSchema.parse(response.data?.data ?? response.data);
};

export const createScorecard = async (payload: CreateScorecardRequest): Promise<Scorecard> => {
  const body = createScorecardRequestSchema.parse(payload);
  const response = await apiClient.post("/scorecards/", body);
  return scorecardSchema.parse(response.data?.data ?? response.data);
};

export const updateScorecard = async (
  scorecardId: string,
  payload: UpdateScorecardRequest,
): Promise<Scorecard> => {
  const body = updateScorecardRequestSchema.parse(payload);
  const response = await apiClient.put(`/scorecards/${scorecardId}`, body);
  return scorecardSchema.parse(response.data?.data ?? response.data);
};

export const deleteScorecard = async (scorecardId: string) => {
  const response = await apiClient.delete(`/scorecards/${scorecardId}`);
  return basicScorecardActionResponseSchema.parse(response.data);
};
