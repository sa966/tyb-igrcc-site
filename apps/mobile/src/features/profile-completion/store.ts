import type { ProfileCompletionStatus } from "@tyb/schema";

/**
 * Drives the profile-completion pop-up rendered by <ProfileCompletionHost />.
 *
 * Two ways in:
 *  - "prompt": the player home asks once per session when the account still
 *    needs a verified email, a confirmed handicap and/or a gender.
 *  - "email": a payment was refused because the account has no verified
 *    email — only the email step is shown, and the caller waits on the
 *    promise to know whether to retry the payment.
 */
export type CompletionStep = "email" | "handicap" | "gender";

/** Whether the status reports gender as missing (`needs_gender`, or
 *  "gender" in a `missing` list). */
export function needsGender(status: ProfileCompletionStatus): boolean {
  const s = status as ProfileCompletionStatus & { needs_gender?: boolean; missing?: unknown };
  if (s.needs_gender === true) return true;
  return Array.isArray(s.missing) && s.missing.includes("gender");
}

export interface CompletionRequest {
  id: number;
  mode: "prompt" | "email";
  steps: CompletionStep[];
  status: ProfileCompletionStatus | null;
  /** Resolved true once every step is done, false if the user backed out. */
  resolve: (done: boolean) => void;
}

type Listener = (request: CompletionRequest | null) => void;

let current: CompletionRequest | null = null;
let nextId = 1;
const listeners = new Set<Listener>();
/** Account the automatic prompt already ran for in this app session. */
let promptedFor: string | null = null;

function emit() {
  listeners.forEach((l) => l(current));
}

export function subscribeProfileCompletion(listener: Listener): () => void {
  listeners.add(listener);
  listener(current);
  return () => {
    listeners.delete(listener);
  };
}

function open(mode: CompletionRequest["mode"], steps: CompletionStep[], status: ProfileCompletionStatus | null) {
  return new Promise<boolean>((resolve) => {
    // A payment gate pre-empts an open prompt; the prompt resolves "not done".
    current?.resolve(false);
    current = { id: nextId++, mode, steps, status, resolve };
    emit();
  });
}

/** Close the pop-up and settle whoever opened it. */
export function finishProfileCompletion(id: number, done: boolean) {
  if (!current || current.id !== id) return;
  const req = current;
  current = null;
  emit();
  req.resolve(done);
}

/** Player home: show the prompt once per session per account. */
export function promptProfileCompletion(accountId: string, status: ProfileCompletionStatus) {
  if (promptedFor === accountId || current) return;
  const steps: CompletionStep[] = [];
  if (status.needs_email) steps.push("email");
  if (status.needs_handicap) steps.push("handicap");
  if (needsGender(status)) steps.push("gender");
  if (steps.length === 0) return;
  promptedFor = accountId;
  void open("prompt", steps, status);
}

/** Payment gate: collect + verify an email. Resolves true when verified. */
export function requestVerifiedEmail(): Promise<boolean> {
  if (current?.mode === "email") {
    // Already asking — share the outcome.
    const req = current;
    return new Promise((resolve) => {
      const prev = req.resolve;
      req.resolve = (done) => {
        prev(done);
        resolve(done);
      };
    });
  }
  return open("email", ["email"], null);
}

/** Sign-out: forget the per-session prompt and close anything open. */
export function resetProfileCompletion() {
  promptedFor = null;
  if (current) finishProfileCompletion(current.id, false);
}
