import { z } from "zod";

import { toCamelCaseDeep } from "@/lib/case";

// Wire is snake_case and serialize_response drops null fields, so every
// optional field may be absent. Parsed after toCamelCaseDeep.

export const SUPPORT_STATUSES = ["open", "in_progress", "resolved", "closed"] as const;
export type SupportStatus = (typeof SUPPORT_STATUSES)[number];

export const SUPPORT_CATEGORIES = ["refund", "booking", "payment", "membership", "app", "other"] as const;
export type SupportCategory = (typeof SUPPORT_CATEGORIES)[number];

const optionalString = z.string().nullable().optional();
const optionalNumber = z
  .union([z.number(), z.string()])
  .nullable()
  .optional()
  .transform((v) => (v == null || v === "" ? null : Number(v)));

const golferSummarySchema = z.object({
  id: optionalString,
  name: optionalString,
  email: optionalString,
  phone: optionalString,
  tybid: optionalString,
});

const bookingSummarySchema = z.object({
  id: optionalString,
  bookingReference: optionalString,
  teeDate: optionalString,
  teeTime: optionalString,
  totalPrice: optionalNumber,
  bookingStatus: optionalString,
});

const paymentSummarySchema = z.object({
  id: optionalString,
  reference: optionalString,
  amount: optionalNumber,
  status: optionalString,
});

export const supportMessageSchema = z.object({
  id: z.string(),
  authorRole: z.string().optional().default("golfer"),
  authorName: optionalString,
  body: z.string().optional().default(""),
  createdAt: optionalString,
});

const supportRequestObject = z.object({
  id: z.string(),
  reference: z.string().optional().default(""),
  category: z.string().optional().default("other"),
  subject: z.string().optional().default(""),
  message: optionalString,
  status: z.string().optional().default("open"),
  bookingId: optionalString,
  paymentId: optionalString,
  accountId: optionalString,
  golfer: golferSummarySchema.nullable().optional(),
  booking: bookingSummarySchema.nullable().optional(),
  payment: paymentSummarySchema.nullable().optional(),
  assignedTo: optionalString,
  createdAt: optionalString,
  updatedAt: optionalString,
  lastMessageAt: optionalString,
  resolvedAt: optionalString,
  messages: z.array(supportMessageSchema).optional().default([]),
});

export const supportRequestSchema = z.preprocess(toCamelCaseDeep, supportRequestObject);

export type SupportMessage = z.infer<typeof supportMessageSchema>;
export type SupportRequest = z.infer<typeof supportRequestObject>;
export type SupportGolfer = z.infer<typeof golferSummarySchema>;

const countsObject = z.object({
  open: z.number().optional().default(0),
  inProgress: z.number().optional().default(0),
  resolved: z.number().optional().default(0),
  closed: z.number().optional().default(0),
});

export type SupportCounts = z.infer<typeof countsObject>;

export const supportCountsSchema = z.preprocess(toCamelCaseDeep, countsObject);

export const paginationMetaSchema = z.preprocess(
  toCamelCaseDeep,
  z.object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  }),
);

export type SupportListParams = {
  status?: SupportStatus;
  category?: SupportCategory;
  q?: string;
  page?: number;
  pageSize?: number;
};

export type SupportListResult = {
  items: SupportRequest[];
  counts: SupportCounts;
  page: number;
  pageSize: number;
  total: number;
};
