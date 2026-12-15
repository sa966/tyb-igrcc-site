import { apiClient } from "../client";
import {
  broadcastAudienceResponseSchema,
  broadcastHistoryResponseSchema,
  broadcastRecordSchema,
  broadcastRequestSchema,
  broadcastResponseSchema,
  membershipLinkRequestSchema,
  membershipLinkResponseSchema,
  type BroadcastRecord,
  type BroadcastRequest,
  type BroadcastResponse,
  type MembershipLinkRequest,
  type MembershipLinkResponse,
} from "../schemas/broadcast.schema";

/**
 * Accurate recipient count for a given targeting, without sending anything --
 * the same WHERE clause the send itself uses, so the preview always matches
 * what actually goes out.
 */
export const getBroadcastAudience = async (
  accountTypes?: string[],
): Promise<{ recipients: number }> => {
  const params = accountTypes?.length ? { account_types: accountTypes.join(",") } : undefined;
  const response = await apiClient.get("/notifications/broadcast/audience/", { params });
  const parsed = broadcastAudienceResponseSchema.parse(response.data);
  return parsed.data;
};

/**
 * Send "club news & offers" to a targeted (or, by default, every active
 * non-guest) account.
 *
 * One-way: it persists a `club_news` row per recipient and cannot be
 * recalled, so the caller must confirm with the user before invoking this.
 */
export const broadcastClubNews = async (payload: BroadcastRequest): Promise<BroadcastResponse> => {
  const validated = broadcastRequestSchema.parse(payload);
  const response = await apiClient.post<BroadcastResponse>("/notifications/broadcast", {
    title: validated.title,
    message: validated.message,
    account_types: validated.accountTypes?.length ? validated.accountTypes : undefined,
    action_url: validated.actionUrl || undefined,
    send_push: validated.sendPush,
    send_email: validated.sendEmail,
  });
  return broadcastResponseSchema.parse(response.data);
};

/** Broadcast send history, newest first. */
export const getBroadcastHistory = async (params?: {
  page?: number;
  pageSize?: number;
}): Promise<BroadcastRecord[]> => {
  const response = await apiClient.get("/notifications/broadcast/", {
    params: { page: params?.page ?? 1, page_size: params?.pageSize ?? 20 },
  });
  const parsed = broadcastHistoryResponseSchema.parse(response.data);
  return (parsed.data ?? []).map((item) => broadcastRecordSchema.parse(item));
};

/**
 * Staff-initiated link of a legacy membership record onto a live account.
 *
 * Runs the same non-destructive merge as the self-service OTP path, with the
 * email-match guard skipped. The legacy record ends up deactivated, so this
 * needs a deliberate confirmation too.
 */
export const linkMembershipByStaff = async (
  payload: MembershipLinkRequest
): Promise<MembershipLinkResponse> => {
  const validated = membershipLinkRequestSchema.parse(payload);
  const response = await apiClient.post<MembershipLinkResponse>(
    "/accounts/membership-sync/link-by-staff",
    validated
  );
  return membershipLinkResponseSchema.parse(response.data);
};
