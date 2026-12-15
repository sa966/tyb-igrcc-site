"use client";

import { PropsWithChildren, type ReactElement, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

import { useSidebar } from "@/contexts/sidebar-context";
import Sidebar from "./sidebar";
import { cn } from "@/lib/utils";
import { useMe } from "@/hooks/use-me";
import { logout } from "@/api/agents/auth";
import { canAccessRoute, homeRouteFor, isConsoleRole } from "@/lib/roles";
import { useMyAccess } from "@/hooks/use-access";
import { useStaffAlerts } from "@/hooks/use-staff-alerts";
import { AppHeader } from "./app-header";
import { RouteTabs } from "@/components/ops/page-kit";
import { adminWorkspaceForPath } from "@/lib/admin-workspaces";
import { GolfOperationsNav } from "./golf-operations-nav";
import { golfOperationSectionForPath } from "@/lib/golf-operations";

type ManagementLayoutContentProps = PropsWithChildren<{
  // Read server-side from the account cookie (next/headers) so the sidebar's
  // very first client render already matches what the server sent -- no
  // waiting on a post-hydration effect to swap from a role-less nav to the
  // real one.
  initialAccountType?: string;
}>;

export function ManagementLayoutContent({
  children,
  initialAccountType,
}: ManagementLayoutContentProps): ReactElement {
  const { isCollapsed } = useSidebar();
  const router = useRouter();
  const pathname = usePathname();
  const isGolfOperation = Boolean(golfOperationSectionForPath(pathname));
  const workspace = adminWorkspaceForPath(pathname);
  const { account } = useMe();

  const accountType = account?.accountType ?? initialAccountType;
  const { data: access } = useMyAccess(isConsoleRole(accountType));
  useStaffAlerts(isConsoleRole(accountType));

  // Same permissions the sidebar renders from (GET /access/me/), so every
  // visible link is a page the role may stay on, and every page a role may
  // not use bounces it to its own home.
  useEffect(() => {
    if (!accountType) return;
    if (!isConsoleRole(accountType)) {
      // golfer / guest / dev: not a console account. Drop the session and
      // send them to login, which explains where to go instead.
      // End the server session too: with the HttpOnly cookie still set, the
      // proxy would bounce /login straight back here.
      void logout()
        .catch(() => undefined)
        .finally(() => router.replace(`/login?error=not-staff`));
      return;
    }
    if (!access || canAccessRoute(access, pathname)) return;
    const home = homeRouteFor(accountType, access);
    if (home && home !== pathname) {
      router.replace(home);
    }
  }, [accountType, access, pathname, router]);

  return (
    <div className="relative min-h-screen bg-background text-foreground">
      <Sidebar initialAccountType={initialAccountType} />

      <div
        className={cn(
          "relative z-10 flex min-h-screen flex-col transition-[margin] duration-300",
          isCollapsed ? "lg:ml-20" : "lg:ml-60",
        )}
      >
        <AppHeader />

        {/* overflow-x-clip, not overflow-hidden: sticky page headers need main to not be a scroll container. */}
        <main
          className="flex flex-1 flex-col overflow-x-clip pb-10 pt-5 md:px-3 md:pt-4"
          data-admin-workspace=""
          data-golf-workspace={isGolfOperation ? "" : undefined}
        >
          <div className="mx-auto w-full max-w-[1440px] space-y-8">
            {isGolfOperation ? <GolfOperationsNav access={access} pathname={pathname} /> : null}
            {workspace && canAccessRoute(access, pathname) ? (
              <RouteTabs label={workspace.label} tabs={workspace.pages} />
            ) : null}
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
