import { apiClient } from "../client";
import {
  paginationMetaSchema,
  supportCountsSchema,
  supportRequestSchema,
  type SupportListParams,
  type SupportListResult,
  type SupportRequest,
  type SupportStatus,
} from "../schemas/support.schema";

type Envelope = Record<string, unknown>;

const asObject = (value: unknown): Envelope =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Envelope) : {};

/** `counts` and paging may sit at the top level, in `meta`, or in `data` -- accept any. */
const unwrapList = (body: unknown, params: SupportListParams): SupportListResult => {
  const root = asObject(body);
  const data = root.data;
  const dataObj = asObject(data);
  const rawItems = Array.isArray(data)
    ? data
    : Array.isArray(dataObj.items)
      ? dataObj.items
      : Array.isArray(dataObj.results)
        ? dataObj.results
        : [];
  const rawMeta = { ...asObject(dataObj.meta), ...asObject(root.meta) };
  const rawCounts = root.counts ?? rawMeta.counts ?? dataObj.counts ?? {};
  const meta = paginationMetaSchema.parse(rawMeta);
  const items = rawItems.map((item) => supportRequestSchema.parse(item));
  return {
    items,
    counts: supportCountsSchema.parse(asObject(rawCounts)),
    page: meta.page ?? params.page ?? 1,
    pageSize: meta.pageSize ?? params.pageSize ?? 20,
    total: meta.total ?? Number(dataObj.total ?? items.length),
  };
};

const unwrapItem = (body: unknown): SupportRequest => {
  const root = asObject(body);
  return supportRequestSchema.parse(root.data ?? body);
};

export const getSupportRequests = async (params: SupportListParams): Promise<SupportListResult> => {
  const response = await apiClient.get("/support/admin/requests/", {
    params: {
      status: params.status || undefined,
      category: params.category || undefined,
      q: params.q || undefined,
      page: params.page,
      page_size: params.pageSize,
    },
  });
  return unwrapList(response.data, params);
};

export const getSupportRequest = async (id: string): Promise<SupportRequest> => {
  const response = await apiClient.get(`/support/admin/requests/${id}/`);
  return unwrapItem(response.data);
};

/** Staff reply. Without `status` the API moves open -> in_progress. */
export const replyToSupportRequest = async (
  id: string,
  input: { body: string; status?: SupportStatus },
): Promise<void> => {
  await apiClient.post(`/support/admin/requests/${id}/messages/`, input);
};

export const updateSupportRequest = async (
  id: string,
  input: { status?: SupportStatus; assigned_to?: string | null },
): Promise<void> => {
  await apiClient.patch(`/support/admin/requests/${id}/`, input);
};
