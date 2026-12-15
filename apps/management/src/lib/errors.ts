import { isAxiosError } from "axios";
import { ZodError } from "zod";

/** Server text that must never reach the screen: HTML error pages (a proxy's
 *  "502 Bad Gateway"), stack traces, raw SQL/driver errors and other dumps. */
const UNSAFE_TEXT =
  /<\s*(!doctype|html|head|body|center|h1|title|pre)\b|Traceback \(most recent call last\)|\bat [\w.$]+ \(|asyncpg|psycopg|sqlalchemy|SELECT .* FROM|Request failed with status code|Internal Server Error|Bad Gateway|Gateway Time-?out|Service Unavailable|nginx/i;

/** A message fit to show a person, or undefined. */
const safe = (text?: string | null): string | undefined => {
  const t = text?.trim();
  if (!t || t.length > 300 || UNSAFE_TEXT.test(t)) return undefined;
  return t;
};

/** Plain words for failures that carry no usable message. */
const byStatus = (status?: number): string | undefined => {
  if (status === 502 || status === 503 || status === 504) return "The server is busy right now. Try again in a moment.";
  if (status === 429) return "Too many requests. Wait a moment and try again.";
  if (status === 401) return "Your session has ended. Sign in again.";
  if (status === 403) return "You don't have permission to do that.";
  if (status === 404) return "That item couldn't be found.";
  return undefined;
};

type ErrorPayload = {
  message?: string;
  // Usually a string, but this app's generic exception handler wraps
  // unhandled backend errors as {message: "Something went wrong", error:
  // {detail: "<the actual exception message>"}} -- the useful part is
  // nested, not the generic top-level message.
  error?: string | { detail?: string; message?: string };
  detail?: string;
  errors?: unknown;
  data?: unknown;
};

const extractFromErrorsArray = (value: unknown): string | undefined => {
  if (!Array.isArray(value)) return undefined;

  for (const entry of value) {
    if (typeof entry === "string" && safe(entry)) {
      return safe(entry);
    }
    if (entry && typeof entry === "object") {
      const nested = extractMessage(entry as ErrorPayload);
      if (nested) {
        return nested;
      }
    }
  }

  return undefined;
};

const extractMessage = (payload?: unknown): string | undefined => {
  if (!payload) return undefined;

  if (typeof payload === "string") {
    return safe(payload);
  }

  if (typeof payload !== "object") {
    return undefined;
  }

  const candidate = payload as ErrorPayload;

  // The generic exception handler's top-level message is never worth
  // showing -- prefer the real detail nested under `error` when present.
  if (candidate.message === "Something went wrong" && candidate.error && typeof candidate.error === "object") {
    const nestedDetail = candidate.error.detail ?? candidate.error.message;
    if (typeof nestedDetail === "string" && safe(nestedDetail)) {
      return safe(nestedDetail);
    }
  }

  if (typeof candidate.message === "string" && safe(candidate.message)) {
    return safe(candidate.message);
  }

  if (typeof candidate.error === "string" && safe(candidate.error)) {
    return safe(candidate.error);
  }

  if (candidate.error && typeof candidate.error === "object") {
    const nestedDetail = candidate.error.detail ?? candidate.error.message;
    if (typeof nestedDetail === "string" && safe(nestedDetail)) {
      return safe(nestedDetail);
    }
  }

  if (typeof candidate.detail === "string" && safe(candidate.detail)) {
    return safe(candidate.detail);
  }

  const nestedErrors = extractFromErrorsArray(candidate.errors);
  if (nestedErrors) {
    return nestedErrors;
  }

  if (candidate.data) {
    const nested = extractMessage(candidate.data);
    if (nested) {
      return nested;
    }
  }

  return undefined;
};

export function getErrorMessage(error: unknown, fallback = "Something went wrong"): string {
  if (typeof error === "string") {
    return safe(error) ?? fallback;
  }

  if (Array.isArray(error)) {
    const first = error.find((entry) => typeof entry === "string" && safe(entry));
    return typeof first === "string" ? first.trim() : fallback;
  }

  if (isAxiosError(error)) {
    const status = error.response?.status;
    // A gateway/proxy failure: its body is an HTML page, never a message.
    if (status === 502 || status === 503 || status === 504) return byStatus(status)!;
    if (!error.response) {
      return error.code === "ECONNABORTED"
        ? "The request took too long. Try again."
        : "Can't reach the server. Check your connection and try again.";
    }
    return extractMessage(error.response.data) ?? byStatus(status) ?? fallback;
  }

  if (error instanceof ZodError) {
    return fallback;
  }

  if (error instanceof Error) {
    return safe(error.message) ?? fallback;
  }

  if (error && typeof error === "object") {
    return extractMessage(error) ?? fallback;
  }

  return fallback;
}
