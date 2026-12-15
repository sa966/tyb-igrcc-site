import type { AuthAccount } from "@/api/schemas/auth.schema";
import type { Account as ProfileAccount } from "@/api/schemas/accounts.schema";

export function mergeAccountDetails(
  base: AuthAccount | null | undefined,
  profile: ProfileAccount | null | undefined,
): AuthAccount | null {
  if (!base && !profile) {
    return null;
  }

  const merged: AuthAccount = {
    id: profile?.id ?? base?.id ?? "",
    email: profile?.email ?? base?.email ?? "",
    firstName: profile?.firstName ?? base?.firstName ?? "",
    lastName: profile?.lastName ?? base?.lastName ?? "",
    username: profile?.username ?? base?.username ?? "",
    accountType: profile?.accountType ?? base?.accountType ?? "admin",
    isActive: base?.isActive ?? true,
    isVerified: base?.isVerified ?? true,
    profileImageUrl: base?.profileImageUrl ?? null,
    isMember: base?.isMember ?? false,
    membershipNumber: base?.membershipNumber ?? null,
  };

  return merged;
}

