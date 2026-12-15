import { z } from "zod";

import { apiClient } from "../client";

const nullableNumber = z
  .union([z.number(), z.string()])
  .nullable()
  .optional()
  .transform((v) => (v == null || v === "" ? null : Number(v)));

export const handicapRequestSchema = z.object({
  id: z.string(),
  account_id: z.string(),
  current_handicap: nullableNumber,
  requested_handicap: z.union([z.number(), z.string()]).transform(Number),
  live_handicap: nullableNumber,
  reason: z.string().nullable().optional(),
  status: z.enum(["pending", "approved", "rejected"]),
  review_note: z.string().nullable().optional(),
  reviewed_at: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
  first_name: z.string().nullable().optional(),
  last_name: z.string().nullable().optional(),
  username: z.string().nullable().optional(),
  email: z.string().nullable().optional(),
  tybid: z.string().nullable().optional(),
  profile_image_url: z.string().nullable().optional(),
});

export type HandicapRequest = z.infer<typeof handicapRequestSchema>;
export type HandicapRequestStatus = HandicapRequest["status"];

const listResponseSchema = z.object({ data: z.array(handicapRequestSchema).nullable().optional() });
const itemResponseSchema = z.object({ data: handicapRequestSchema });

/** Players' handicap change requests, pending first. */
export const getHandicapRequests = async (status?: HandicapRequestStatus): Promise<HandicapRequest[]> => {
  const response = await apiClient.get("/accounts/handicap-requests/", {
    params: status ? { status } : undefined,
  });
  return listResponseSchema.parse(response.data).data ?? [];
};

/** Approve: sets the player's handicap index and notifies them. */
export const approveHandicapRequest = async (id: string, note?: string): Promise<HandicapRequest> => {
  const response = await apiClient.post(`/accounts/handicap-requests/${id}/approve/`, { note: note || undefined });
  return itemResponseSchema.parse(response.data).data;
};

/** Reject with a note the player sees. */
export const rejectHandicapRequest = async (id: string, note: string): Promise<HandicapRequest> => {
  const response = await apiClient.post(`/accounts/handicap-requests/${id}/reject/`, { note });
  return itemResponseSchema.parse(response.data).data;
};
