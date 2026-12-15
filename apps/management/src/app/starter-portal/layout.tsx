"use client";

import { PropsWithChildren, type ReactElement, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import Image from "next/image";
import { LogOut } from "lucide-react";

import { useMe } from "@/hooks/use-me";
import { logout } from "@/api/agents/auth";
import { OpsButton } from "@/components/ops/controls";
import { APP_ASSETS, APP_STRINGS } from "@/constants/app-strings";

const LOGIN_PATH = "/starter-portal/login";

export default function StarterPortalLayout({ children }: PropsWithChildren): ReactElement {
  const router = useRouter();
  const pathname = usePathname();
  const { account, isAuthenticated } = useMe();

  // Sign-in, forgot and reset password share the console's pages; the starters host serves them without the prefix.
  const isLoginPage = /(^|\/)(login|forgot-password|reset-password)$/.test(pathname);
  const accountType = account?.accountType?.toLowerCase();
  const isStarter = accountType === "starter";

  useEffect(() => {
    if (isLoginPage) return;
    if (!isAuthenticated) {
      router.replace(`${LOGIN_PATH}?redirectTo=${encodeURIComponent(pathname)}`);
      return;
    }
    if (!isStarter) {
      // A non-starter account somehow ended up with a valid session on this
      // portal (e.g. switched accounts in another tab) -- sign them out
      // rather than showing them starter tools they shouldn't have.
      void logout()
        .catch(() => undefined)
        .finally(() => router.replace(LOGIN_PATH));
    }
  }, [isLoginPage, isAuthenticated, isStarter, pathname, router]);

  if (isLoginPage) {
    return <>{children}</>;
  }

  // Always render the same shell on the server and on the client's first
  // render pass -- isAuthenticated/isStarter come from a cookie read that's
  // only available client-side (js-cookie), so branching the tree shape on
  // it here caused a real hydration mismatch (server always sees
  // unauthenticated, client immediately sees the real session), which made
  // React discard and rebuild the whole tree on mount and could orphan
  // in-flight data fetches on the page underneath. Auth enforcement is
  // handled by the redirect effect above instead; unauthenticated/wrong-role
  // visitors see this shell for a single frame before being redirected away.

  // logout() ends the HttpOnly session and clears the cached account, even if the request fails.
  const handleSignOut = () => {
    void logout()
      .catch(() => undefined)
      .finally(() => router.replace(LOGIN_PATH));
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="flex items-center justify-between border-b border-primary/10 bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <span className="relative flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-md bg-primary/8 ring-1 ring-ring/15">
            <Image
              src={APP_ASSETS.logo}
              alt={`${APP_STRINGS.organizationShortName} logo`}
              fill
              sizes="36px"
              className="object-contain"
              priority
            />
          </span>
          <div>
            <p className="text-sm font-semibold text-slate-900">TYB Starter Portal</p>
            <p className="text-xs text-muted-foreground" suppressHydrationWarning>
              {account
                ? [account.firstName, account.lastName].filter(Boolean).join(" ") || account.username
                : " "}
            </p>
          </div>
        </div>
        <OpsButton variant="ghost" size="sm" onClick={handleSignOut} className="gap-2">
          <LogOut className="h-4 w-4" />
          Sign out
        </OpsButton>
      </header>
      <main data-admin-workspace="" data-golf-workspace="">
        <div className="mx-auto w-full max-w-[1440px]">{children}</div>
      </main>
    </div>
  );
}
