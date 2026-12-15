import type { Metadata } from "next";
import { cookies } from "next/headers";
import type { PropsWithChildren, ReactElement } from "react";

import { COOKIE_KEYS } from "@/constants";
import { SidebarProvider } from "@/contexts/sidebar-context";
import { ManagementLayoutContent } from "./components/management-layout-content";

export const metadata: Metadata = {
  title: "Admin | TYB IGRCC",
  robots: { index: false, follow: false },
};


// The account cookie is plain (non-httpOnly, see src/constants/cookies.ts),
// so it's already sent on every request -- reading it here lets the very
// first server-rendered HTML show the right role-filtered sidebar instead of
// a generic one that gets swapped out after the client mounts.
function readAccountTypeFromCookie(rawAccount: string | undefined): string | undefined {
  if (!rawAccount) return undefined;

  // js-cookie (used client-side to write this cookie) percent-encodes the
  // value; next/headers' cookies().get() hands back that raw encoded string
  // instead of decoding it like js-cookie's own getter does. Skipping this
  // step means JSON.parse always throws here, so the server never agrees
  // with the client on the first render -- a hydration mismatch that forces
  // a full page reload on every load.
  let decoded = rawAccount;
  try {
    decoded = decodeURIComponent(rawAccount);
  } catch {
    // Already-decoded or malformed -- fall through and try parsing as-is.
  }

  try {
    const parsed = JSON.parse(decoded) as { accountType?: string; account_type?: string };
    const accountType = parsed.accountType ?? parsed.account_type;
    return accountType ? accountType.toLowerCase() : undefined;
  } catch {
    return undefined;
  }
}

export default async function ManagementLayout({
  children,
}: PropsWithChildren): Promise<ReactElement> {
  const cookieStore = await cookies();
  const initialAccountType = readAccountTypeFromCookie(
    cookieStore.get(COOKIE_KEYS.ACCOUNT)?.value,
  );

  return (
    <SidebarProvider>
        <ManagementLayoutContent initialAccountType={initialAccountType}>
          {children}
        </ManagementLayoutContent>
    </SidebarProvider>
  );
}
