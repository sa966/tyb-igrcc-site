import { z } from "zod";

/**
 * Structured staff email: a subject, an optional heading, a greeting, one to
 * eight titled sections, an optional button and small print. The API renders
 * it into the club's email layout; nothing here is free-form HTML.
 */

export const MAIL_LIMITS = {
  subject: 150,
  heading: 120,
  sectionTitle: 100,
  sectionBody: 2000,
  sections: 8,
  buttonLabel: 40,
  note: 300,
  recipients: 200,
} as const;

export const MEMBERSHIP_STATUSES = [
  { value: "any", label: "Any" },
  { value: "active", label: "Active members" },
  { value: "expired", label: "Expired" },
  { value: "unpaid", label: "Unpaid" },
  { value: "none", label: "No membership" },
] as const;

export const MAIL_ACCOUNT_TYPES = [
  { value: "golfer", label: "Golfers" },
  { value: "staff", label: "Staff" },
  { value: "starter", label: "Starters" },
  { value: "marshal", label: "Marshals" },
  { value: "admin", label: "Admins" },
] as const;

const httpsUrl = z
  .string()
  .trim()
  .url("Enter a full link, e.g. https://tybigrcc.ng")
  .refine((value) => value.toLowerCase().startsWith("https://"), "The link must start with https://");

export const mailMessageSchema = z.object({
  subject: z.string().trim().min(1, "Subject is required").max(MAIL_LIMITS.subject, `Subject must be ${MAIL_LIMITS.subject} characters or fewer`),
  heading: z.string().trim().max(MAIL_LIMITS.heading).optional(),
  greeting: z.boolean(),
  sections: z
    .array(
      z.object({
        title: z.string().trim().max(MAIL_LIMITS.sectionTitle).optional(),
        body: z.string().trim().min(1, "Each section needs some text").max(MAIL_LIMITS.sectionBody),
      }),
    )
    .min(1, "Add at least one section")
    .max(MAIL_LIMITS.sections),
  button: z.object({ label: z.string().trim().min(1, "Button text is required").max(MAIL_LIMITS.buttonLabel), url: httpsUrl }).optional(),
  note: z.string().trim().max(MAIL_LIMITS.note).optional(),
});

export type MailMessage = z.infer<typeof mailMessageSchema>;

/** What the composer edits: plain strings, turned into a MailMessage on send. */
export type MailDraft = {
  subject: string;
  heading: string;
  greeting: boolean;
  sections: Array<{ title: string; body: string }>;
  buttonLabel: string;
  buttonUrl: string;
  note: string;
};

export const emptyDraft = (): MailDraft => ({
  subject: "",
  heading: "",
  greeting: true,
  sections: [{ title: "", body: "" }],
  buttonLabel: "",
  buttonUrl: "",
  note: "",
});

const blank = (value: string) => (value.trim() === "" ? undefined : value.trim());

/** Validates a draft; returns the message or the first thing to fix. */
export function draftToMessage(draft: MailDraft): { ok: true; message: MailMessage } | { ok: false; error: string } {
  const hasButton = draft.buttonLabel.trim() !== "" || draft.buttonUrl.trim() !== "";
  const parsed = mailMessageSchema.safeParse({
    subject: draft.subject,
    heading: blank(draft.heading),
    greeting: draft.greeting,
    sections: draft.sections.map((s) => ({ title: blank(s.title), body: s.body })),
    button: hasButton ? { label: draft.buttonLabel, url: draft.buttonUrl } : undefined,
    note: blank(draft.note),
  });
  if (parsed.success) return { ok: true, message: parsed.data };
  return { ok: false, error: parsed.error.issues[0]?.message ?? "Check the email and try again" };
}

export type MailAudience = {
  accountTypes: string[];
  planIds: string[];
  membershipStatus: string;
};

export type MailSendResult = {
  sent: number;
  failed: Array<{ recipient: string; error: string }>;
};

export type MailHistoryItem = {
  id: string;
  name: string | null;
  subject: string;
  recipientCount: number;
  sentCount: number;
  failedCount: number;
  status: string;
  createdAt: string | null;
  createdByName: string | null;
};

export type MailHistoryResult = {
  items: MailHistoryItem[];
  page: number;
  pageSize: number;
  total: number;
};
