import { z } from "zod";

import { apiClient } from "../client";

const nullableString = z.string().nullable().optional();

export const accountContactSchema = z.object({
  account_id: z.string(),
  tybid: nullableString,
  email: nullableString,
  phone_number: nullableString,
  is_verified: z.boolean().optional().default(false),
  is_activated: z.boolean().optional().default(false),
  last_activation_sent_at: nullableString,
});

export type AccountContact = z.infer<typeof accountContactSchema>;

const activationSchema = z.object({
  sent: z.boolean().optional().default(false),
  reason: nullableString,
  masked_destination: nullableString,
});

export const accountContactUpdateSchema = accountContactSchema.extend({
  changed_fields: z.array(z.string()).optional().default([]),
  activation: activationSchema.optional(),
});

export type AccountContactUpdateResult = z.infer<typeof accountContactUpdateSchema>;

export const accountContactAuditSchema = z.object({
  id: z.string(),
  account_id: z.string(),
  field: z.string(),
  old_value: nullableString,
  new_value: nullableString,
  changed_by: nullableString,
  changed_by_name: nullableString,
  changed_by_role: nullableString,
  reason: z.string(),
  created_at: z.string(),
});

export type AccountContactAuditEntry = z.infer<typeof accountContactAuditSchema>;

export type AccountContactUpdatePayload = {
  email?: string;
  phone_number?: string;
  reason: string;
  send_activation: boolean;
  /** Staff confirmed the email with the member (e.g. the code never arrived). */
  mark_email_verified?: boolean;
};

/** Contact details + first-time activation status for one account. */
export const getAccountContact = async (accountId: string): Promise<AccountContact> => {
  const response = await apiClient.get(`/account-contacts/${accountId}/`);
  return z.object({ data: accountContactSchema }).parse(response.data).data;
};

/** Desk-assisted contact update (reason required, audited); optionally sends
 *  a first-time activation code to the (new) email. */
export const updateAccountContact = async (
  accountId: string,
  payload: AccountContactUpdatePayload,
): Promise<AccountContactUpdateResult> => {
  const response = await apiClient.post(`/account-contacts/${accountId}/`, payload);
  return z.object({ data: accountContactUpdateSchema }).parse(response.data).data;
};

export const deskCodeSchema = z.object({
  issued: z.boolean(),
  reason: nullableString,
  code: nullableString,
  tybid: nullableString,
  expires_at: nullableString,
});

export type DeskCode = z.infer<typeof deskCodeSchema>;

/** One-time sign-in code for a member with no email; staff hand it over in person. */
export const issueDeskCode = async (accountId: string): Promise<DeskCode> => {
  const response = await apiClient.post(`/account-contacts/${accountId}/desk-code/`, {});
  return z.object({ data: deskCodeSchema }).parse(response.data).data;
};

/** Every email/phone change on the account, newest first. */
export const getAccountContactAudit = async (accountId: string): Promise<AccountContactAuditEntry[]> => {
  const response = await apiClient.get(`/account-contacts/${accountId}/audit/`);
  return (
    z.object({ data: z.array(accountContactAuditSchema).nullable().optional() }).parse(response.data).data ?? []
  );
};
