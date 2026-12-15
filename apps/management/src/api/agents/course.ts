import { apiClient } from "../client";
import {
  createHoleRequestSchema,
  createTeeBoxRequestSchema,
  deleteResourceResponseSchema,
  holeResponseSchema,
  listHolesParamsSchema,
  listHolesResponseSchema,
  listTeeBoxesParamsSchema,
  listTeeBoxesResponseSchema,
  teeBoxResponseSchema,
  updateHoleRequestSchema,
  updateTeeBoxRequestSchema,
  type Hole,
  type ListHolesParams,
  type ListTeeBoxesParams,
  type TeeBox,
} from "../schemas/course.schema";

const buildQueryString = (params?: Record<string, unknown>) => {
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

export const listHoles = async (params?: ListHolesParams) => {
  const validatedParams = params ? listHolesParamsSchema.parse(params) : undefined;
  const response = await apiClient.get(`/holes${buildQueryString(validatedParams)}`);
  const parsed = listHolesResponseSchema.parse(response.data);
  const items = parsed.data ?? parsed.holes ?? [];

  return {
    items,
    total: parsed.total ?? parsed.meta?.total ?? items.length,
    page: parsed.page ?? parsed.meta?.page ?? validatedParams?.page ?? 1,
    pageSize: parsed.pageSize ?? parsed.meta?.pageSize ?? validatedParams?.pageSize ?? items.length,
    raw: parsed,
  };
};

export const getHole = async (holeId: string): Promise<Hole | null> => {
  const response = await apiClient.get(`/holes/${holeId}`);
  const parsed = holeResponseSchema.parse(response.data);
  return parsed.data ?? parsed.hole ?? null;
};

export const createHole = async (payload: Record<string, unknown>) => {
  const body = createHoleRequestSchema.parse(payload);
  const response = await apiClient.post(`/holes`, body);
  const parsed = holeResponseSchema.parse(response.data);
  return parsed.data ?? parsed.hole ?? null;
};

export const updateHole = async (holeId: string, payload: Record<string, unknown>) => {
  const body = updateHoleRequestSchema.parse(payload);
  const response = await apiClient.put(`/holes/${holeId}`, body);
  
  // Handle envelope structure: {status_code, message, data: {id}}
  const responseData = response.data?.data ?? response.data;
  
  // Check if response only contains an ID (update success response)
  if (responseData && typeof responseData === "object" && "id" in responseData) {
    const responseId = responseData.id as string;
    const keys = Object.keys(responseData);
    
    // If response only has ID field, fetch the full hole
    if (keys.length === 1 && keys[0] === "id") {
      return getHole(responseId);
    }
    
    // Otherwise try to parse as full hole response
    const parsed = holeResponseSchema.safeParse({ data: responseData });
    if (parsed.success && (parsed.data.data || parsed.data.hole)) {
      return parsed.data.data ?? parsed.data.hole ?? null;
    }
    
    // Fallback: fetch by ID
    return getHole(responseId);
  }
  
  // Try to parse as full hole response (wrapped in data/hole)
  const parsed = holeResponseSchema.safeParse(responseData);
  if (parsed.success && (parsed.data.data || parsed.data.hole)) {
    return parsed.data.data ?? parsed.data.hole ?? null;
  }
  
  // If we have the original holeId, try to fetch it
  return getHole(holeId);
};

export const deleteHole = async (holeId: string) => {
  const response = await apiClient.delete(`/holes/${holeId}`);
  return deleteResourceResponseSchema.parse(response.data);
};

export const listTeeBoxes = async (params?: ListTeeBoxesParams) => {
  const validatedParams = params ? listTeeBoxesParamsSchema.parse(params) : undefined;
  const response = await apiClient.get(`/tee_boxes${buildQueryString(validatedParams)}`);
  const parsed = listTeeBoxesResponseSchema.parse(response.data);
  const items = parsed.data ?? parsed.teeBoxes ?? [];

  return {
    items,
    total: parsed.total ?? parsed.meta?.total ?? items.length,
    page: parsed.page ?? parsed.meta?.page ?? validatedParams?.page ?? 1,
    pageSize: parsed.pageSize ?? parsed.meta?.pageSize ?? validatedParams?.pageSize ?? items.length,
    raw: parsed,
  };
};

export const getTeeBox = async (teeBoxId: string): Promise<TeeBox | null> => {
  const response = await apiClient.get(`/tee_boxes/${teeBoxId}`);
  const parsed = teeBoxResponseSchema.parse(response.data);
  return parsed.data ?? parsed.teeBox ?? null;
};

export const createTeeBox = async (payload: Record<string, unknown>) => {
  const body = createTeeBoxRequestSchema.parse(payload);
  const response = await apiClient.post(`/tee_boxes`, body);
  const parsed = teeBoxResponseSchema.parse(response.data);
  return parsed.data ?? parsed.teeBox ?? null;
};

export const updateTeeBox = async (teeBoxId: string, payload: Record<string, unknown>) => {
  const body = updateTeeBoxRequestSchema.parse(payload);
  const response = await apiClient.put(`/tee_boxes/${teeBoxId}`, body);
  const parsed = teeBoxResponseSchema.parse(response.data);
  return parsed.data ?? parsed.teeBox ?? null;
};

export const deleteTeeBox = async (teeBoxId: string) => {
  const response = await apiClient.delete(`/tee_boxes/${teeBoxId}`);
  return deleteResourceResponseSchema.parse(response.data);
};

