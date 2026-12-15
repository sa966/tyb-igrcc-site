import { apiClient } from "../client";
import { getMediaResponseSchema, mediaItemSchema, uploadMediaResponseSchema, type MediaItem } from "../schemas/media.schema";

export type UploadMediaPayload = {
  files: Array<File | Blob>;
  altText?: string;
  caption?: string;
};

export type GetMediaParams = {
  page?: number;
  pageSize?: number;
  search?: string;
};

const buildQuery = (params?: GetMediaParams) => {
  if (!params) return "";
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
};

export const uploadMedia = async (payload: UploadMediaPayload): Promise<MediaItem[]> => {
  const formData = new FormData();
  payload.files.forEach((file) => {
    formData.append("files", file);
  });
  if (payload.altText) {
    formData.append("altText", payload.altText);
  }
  if (payload.caption) {
    formData.append("caption", payload.caption);
  }

  const response = await apiClient.post("/media/upload/", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  const parsed = uploadMediaResponseSchema.parse(response.data);
  const data = Array.isArray(parsed.data) ? parsed.data : parsed.data ? [parsed.data] : [];
  return data.map((item) => mediaItemSchema.parse(item));
};

export const getMedia = async (params?: GetMediaParams): Promise<{
  items: MediaItem[];
  total: number;
  page: number;
  pageSize: number;
}> => {
  const response = await apiClient.get(`/media${buildQuery(params)}`);
  const parsed = getMediaResponseSchema.parse(response.data);
  const items = parsed.data ?? parsed.media ?? [];
  return {
    items,
    total: parsed.meta?.total ?? items.length,
    page: parsed.meta?.page ?? params?.page ?? 1,
    pageSize: parsed.meta?.pageSize ?? params?.pageSize ?? items.length,
  };
};