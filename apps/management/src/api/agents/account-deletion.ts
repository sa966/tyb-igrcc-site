import { z } from "zod";

import { apiClient, publicApiClient } from "../client";

export const DELETION_STATUSES = ["pending", "scheduled", "cancelled", "rejected", "completed"] as const;
export type DeletionRequestStatus = (typeof DELETION_STATUSES)[number];

const nullableString = z.string().nullable().optional();

export const deletionMatchSchema = z.object({
  id: z.string(),
  name: z.string(),
  email: nullableString,
  phone_number: nullableString,
  tybid: nullableString,
  account_type: nullableString,
  is_active: z.boolean(),
  deletion_pending: z.boolean(),
});

export const deletionRequestSchema = z.object({
  id: z.string(),
  account_id: nullableString,
  source: z.enum(["app", "web_form"]),
  status: z.enum(DELETION_STATUSES),
  requester_name: nullableString,
  requester_email: nullableString,
  requester_phone: nullableString,
  requester_tybid: nullableString,
  reason: nullableString,
  staff_note: nullableString,
  requested_at: nullableString,
  processed_at: nullableString,
  cancelled_at: nullableString,
  completed_at: nullableString,
  account_name: nullableString,
  account_email: nullableString,
  account_tybid: nullableString,
  anonymise_after: nullableString,
  /** After an undo: what staff still need to put back by hand. */
  follow_up: z.array(z.string()).optional().default([]),
  matches: z.array(deletionMatchSchema).optional().default([]),
});

export type DeletionMatch = z.infer<typeof deletionMatchSchema>;
export type DeletionRequest = z.infer<typeof deletionRequestSchema>;

export const accountDeletionStatusSchema = z.object({
  account_id: z.string(),
  is_active: z.boolean(),
  deletion_requested_at: nullableString,
  anonymise_after: nullableString,
  anonymized_at: nullableString,
  pending: z.boolean(),
  retention_days: z.number(),
  request: deletionRequestSchema.omit({ matches: true }).nullable().optional(),
  /** Only on the cancel response: what restoring didn't undo (Paystack, auto-renewal, reminders…). */
  follow_up: z.array(z.string()).optional().default([]),
});

export type AccountDeletionStatus = z.infer<typeof accountDeletionStatusSchema>;

const listResponse = z.object({ data: z.array(deletionRequestSchema).nullable().optional() });
const itemResponse = z.object({ data: deletionRequestSchema });
const statusResponse = z.object({ data: accountDeletionStatusSchema });

/** Deletion requests (app + web form), pending first. */
export const getDeletionRequests = async (status?: DeletionRequestStatus): Promise<DeletionRequest[]> => {
  const response = await apiClient.get("/account-deletion/requests/", {
    params: status ? { status } : undefined,
  });
  return listResponse.parse(response.data).data ?? [];
};

/** Verified: deactivate the chosen account now, anonymise after 30 days. */
export const processDeletionRequest = async (
  id: string,
  input: { account_id: string; note?: string },
): Promise<DeletionRequest> => {
  const response = await apiClient.post(`/account-deletion/requests/${id}/process/`, input);
  return itemResponse.parse(response.data).data;
};

export const rejectDeletionRequest = async (id: string, note: string): Promise<DeletionRequest> => {
  const response = await apiClient.post(`/account-deletion/requests/${id}/reject/`, { note });
  return itemResponse.parse(response.data).data;
};

export const getAccountDeletionStatus = async (accountId: string): Promise<AccountDeletionStatus> => {
  const response = await apiClient.get(`/account-deletion/accounts/${accountId}/`);
  return statusResponse.parse(response.data).data;
};

/** Restore an account during the 30-day window. */
export const cancelAccountDeletion = async (accountId: string): Promise<AccountDeletionStatus> => {
  const response = await apiClient.post(`/account-deletion/${accountId}/cancel/`, {});
  return statusResponse.parse(response.data).data;
};

export type PublicDeletionRequestInput = {
  name: string;
  email?: string;
  phone?: string;
  tybid?: string;
  reason?: string;
  /** Honeypot — always empty for people. */
  website?: string;
};

/** Public website form (no auth): creates a ticket for staff to verify. */
export const submitPublicDeletionRequest = async (input: PublicDeletionRequestInput): Promise<string> => {
  const response = await publicApiClient.post("/account-deletion/public-requests/", input);
  const message = (response.data as { message?: unknown })?.message;
  return typeof message === "string" ? message : "We've received your request.";
};
