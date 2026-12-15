import { z } from "zod";

import { apiClient } from "../client";

const text = z.string().nullable().optional();

/** A club-register record a Membership ID points at. */
export const membershipRecordSchema = z.object({
  id: z.string(),
  first_name: text,
  last_name: text,
  email: text,
  phone_number: text,
  tybid: text,
  membership_number: text,
  has_login: z.boolean(),
  already_linked: z.boolean(),
  membership_status: text,
  plan_name: text,
});
export type MembershipRecord = z.infer<typeof membershipRecordSchema>;

/** A sign-up with no membership next to the register record it probably is. */
export const linkCandidateSchema = z.object({
  account_id: z.string(),
  account_tybid: text,
  account_first_name: text,
  account_last_name: text,
  account_email: text,
  account_phone: text,
  account_created_at: text,
  record_id: z.string(),
  record_tybid: z.string(),
  record_membership_number: text,
  record_first_name: text,
  record_last_name: text,
  record_email: text,
  record_phone: text,
  email_match: z.boolean(),
  phone_match: z.boolean(),
  name_match: z.boolean(),
});
export type LinkCandidate = z.infer<typeof linkCandidateSchema>;

/** A member's in-app claim that staff must confirm (their register record has no email). */
export const syncRequestSchema = z.object({
  id: z.string(),
  requester_account_id: z.string(),
  target_account_id: z.string(),
  tybid: z.string(),
  status: z.string(),
  created_at: text,
  requester_email_current: text,
  requester_first_name: text,
  requester_last_name: text,
  requester_phone: text,
  target_email_current: text,
  target_first_name: text,
  target_last_name: text,
  target_phone: text,
});
export type SyncRequest = z.infer<typeof syncRequestSchema>;

export const getMembershipRecord = async (tybid: string): Promise<MembershipRecord> => {
  const response = await apiClient.get("/accounts/membership-sync/record/", { params: { tybid } });
  return z.object({ data: membershipRecordSchema }).parse(response.data).data;
};

export const getLinkCandidates = async (accountId?: string): Promise<LinkCandidate[]> => {
  const response = await apiClient.get("/accounts/membership-sync/candidates/", {
    params: accountId ? { account_id: accountId } : undefined,
  });
  return z.object({ data: z.array(linkCandidateSchema).nullable().optional() }).parse(response.data).data ?? [];
};

/** "Not the same person": hides the pair from the suggestions. */
export const dismissLinkCandidate = async (accountId: string, tybid: string): Promise<void> => {
  await apiClient.post("/accounts/membership-sync/candidates/dismiss/", { account_id: accountId, tybid });
};

export const getPendingSyncRequests = async (): Promise<SyncRequest[]> => {
  const response = await apiClient.get("/accounts/profile/membership-sync/requests/", {
    params: { status: "pending", page_size: 100 },
  });
  return z.object({ data: z.array(syncRequestSchema).nullable().optional() }).parse(response.data).data ?? [];
};

export const reviewSyncRequest = async (id: string, action: "approve" | "reject", reviewNote?: string) => {
  await apiClient.post(`/accounts/profile/membership-sync/requests/${id}/review/`, {
    action,
    review_note: reviewNote || undefined,
  });
};
