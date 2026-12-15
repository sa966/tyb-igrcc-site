import { z } from "zod";

/**
 * Admin "club news & offers" broadcast.
 *
 * `POST /notifications/broadcast/` persists a `club_news` row for every
 * targeted account and cannot be recalled. The UI therefore keeps this
 * schema deliberately strict and mirrors the server's own validation (blank
 * title/message are rejected there with 400).
 */

export const BROADCAST_ACCOUNT_TYPES = [
  "golfer",
  "staff",
  "starter",
  "marshal",
  "admin",
] as const;

export type BroadcastAccountType = (typeof BROADCAST_ACCOUNT_TYPES)[number];

export const broadcastRequestSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Title is required")
    .max(120, "Title must be 120 characters or fewer"),
  message: z
    .string()
    .trim()
    .min(1, "Message is required")
    .max(500, "Message must be 500 characters or fewer"),
  // Omit/empty = every active, non-guest account.
  accountTypes: z.array(z.enum(BROADCAST_ACCOUNT_TYPES)).optional(),
  actionUrl: z.string().trim().max(500).optional(),
  sendPush: z.boolean().optional(),
  sendEmail: z.boolean().optional(),
});

export type BroadcastRequest = z.infer<typeof broadcastRequestSchema>;

/** Count-only response used to preview the blast radius before sending. */
export const broadcastAudienceResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.object({
    recipients: z.number(),
  }),
});

const broadcastRecordRawSchema = z.object({
  id: z.string().nullable().optional(),
  title: z.string().nullable().optional(),
  message: z.string().nullable().optional(),
  action_url: z.string().nullable().optional(),
  actionUrl: z.string().nullable().optional(),
  account_types: z.array(z.string()).nullable().optional(),
  accountTypes: z.array(z.string()).nullable().optional(),
  send_push: z.boolean().nullable().optional(),
  sendPush: z.boolean().nullable().optional(),
  send_email: z.boolean().nullable().optional(),
  sendEmail: z.boolean().nullable().optional(),
  recipient_count: z.number().nullable().optional(),
  recipientCount: z.number().nullable().optional(),
  created_by: z.string().nullable().optional(),
  createdBy: z.string().nullable().optional(),
  first_name: z.string().nullable().optional(),
  firstName: z.string().nullable().optional(),
  last_name: z.string().nullable().optional(),
  lastName: z.string().nullable().optional(),
  created_by_email: z.string().nullable().optional(),
  createdByEmail: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
  createdAt: z.string().nullable().optional(),
});

export const broadcastRecordSchema = broadcastRecordRawSchema.transform((data) => ({
  id: data.id ?? "",
  title: data.title ?? "",
  message: data.message ?? "",
  actionUrl: data.actionUrl ?? data.action_url ?? null,
  accountTypes: data.accountTypes ?? data.account_types ?? null,
  sendPush: data.sendPush ?? data.send_push ?? true,
  sendEmail: data.sendEmail ?? data.send_email ?? false,
  recipientCount: data.recipientCount ?? data.recipient_count ?? 0,
  createdBy: data.createdBy ?? data.created_by ?? null,
  createdByName:
    [data.firstName ?? data.first_name, data.lastName ?? data.last_name]
      .filter(Boolean)
      .join(" ")
      .trim() || null,
  createdByEmail: data.createdByEmail ?? data.created_by_email ?? null,
  createdAt: data.createdAt ?? data.created_at ?? null,
}));

export type BroadcastRecord = z.infer<typeof broadcastRecordSchema>;

export const broadcastResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.object({
    recipients: z.number(),
    broadcast: broadcastRecordRawSchema.optional(),
  }),
});

export const broadcastHistoryResponseSchema = z.object({
  data: z.array(broadcastRecordRawSchema).optional(),
  meta: z
    .object({
      page: z.number().optional(),
      page_size: z.number().optional(),
      pageSize: z.number().optional(),
      total: z.number().optional(),
    })
    .optional(),
});

export type BroadcastAudienceResponse = z.infer<typeof broadcastAudienceResponseSchema>;
export type BroadcastResponse = z.infer<typeof broadcastResponseSchema>;
export type BroadcastHistoryResponse = z.infer<typeof broadcastHistoryResponseSchema>;

/**
 * Staff-initiated membership link.
 *
 * `POST /accounts/membership-sync/link-by-staff/` runs the same
 * non-destructive merge as the self-service OTP path, with the email-match
 * guard skipped. It is irreversible in practice: the legacy record is
 * deactivated and its memberships move to the live account.
 */
export const membershipLinkRequestSchema = z.object({
  account_id: z.string().trim().min(1, "Account is required"),
  tybid: z.string().trim().min(1, "Membership ID is required"),
  review_note: z.string().trim().max(500, "Note must be 500 characters or fewer").optional(),
});

export type MembershipLinkRequest = z.infer<typeof membershipLinkRequestSchema>;

export const membershipLinkResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      request_id: z.string().nullable().optional(),
      status: z.string().optional(),
      linked_via: z.string().optional(),
      merge: z
        .object({
          memberships_moved: z.number().optional(),
          tybid: z.string().nullable().optional(),
          deactivated_account_id: z.string().nullable().optional(),
          merged_at: z.string().nullable().optional(),
        })
        .nullable()
        .optional(),
    })
    .optional(),
});

export type MembershipLinkResponse = z.infer<typeof membershipLinkResponseSchema>;
