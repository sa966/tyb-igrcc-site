/** Membership ID letters: A–Z (from the member's surname) plus the staff "AD/"
 *  series. The number is typed separately, so nobody types "TYB/E118". */
export const MEMBERSHIP_PREFIXES = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ", "AD/"];

/** "E" + "7" -> "E007". The server ignores "/" and a leading "TYB", so this
 *  is all it needs. Empty when either part is missing. */
export function joinMembershipId(prefix: string, number: string): string {
  const digits = number.replace(/\D/g, "");
  return prefix && digits ? `${prefix}${digits.padStart(3, "0")}` : "";
}

/** "TYB/E118", "e-118" or "AD/001" -> { prefix, number }; null when it isn't a
 *  Membership ID (an email or phone, say). */
export function splitMembershipId(value: string): { prefix: string; number: string } | null {
  const compact = value.toUpperCase().replace(/[\s/-]+/g, "").replace(/^TYB(?=[A-Z]{1,3}\d+$)/, "");
  const match = /^([A-Z]{1,2})(\d+)$/.exec(compact);
  if (!match) return null;
  const prefix = MEMBERSHIP_PREFIXES.find((p) => p.replace("/", "") === match[1]);
  return prefix ? { prefix, number: match[2] } : null;
}
