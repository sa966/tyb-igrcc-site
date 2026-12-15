import type { Profile } from "@tyb/schema";

/** The one label for an account's membership standing, shown wherever the
 *  app describes who someone is (profile header, settings). */
export function membershipLabel(profile: Pick<Profile, "membership_standing"> | null | undefined): string {
  switch (profile?.membership_standing) {
    case "active":
      return "TYB Member";
    case "expired":
      return "Member (Expired)";
    default:
      return "Guest Player";
  }
}
