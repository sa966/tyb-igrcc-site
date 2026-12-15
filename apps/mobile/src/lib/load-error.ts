import { serverErrorMessage } from "./errors";

/** Friendly message for a failed load: the server's reason when it sent one,
 *  otherwise a generic connection hint (never axios's "status code 500"). */
export function loadErrorMessage(e: unknown): string {
  return serverErrorMessage(e) ?? "Check your connection and try again.";
}
