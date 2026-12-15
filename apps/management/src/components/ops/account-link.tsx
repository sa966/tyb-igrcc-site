"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { useMyAccess } from "@/hooks/use-access";
import { canAccessRoute } from "@/lib/roles";
import { cn } from "@/lib/utils";

export function AccountLink({ accountId, children, className }: {
  accountId?: string | null;
  children: ReactNode;
  className?: string;
}) {
  const { data: access } = useMyAccess();
  const pathname = usePathname();
  const search = useSearchParams().toString();
  if (!accountId || !canAccessRoute(access, "/accounts")) {
    return <span className={cn("font-semibold", className)}>{children}</span>;
  }

  const accountPath = `/accounts/${encodeURIComponent(accountId)}`;
  if (pathname === accountPath) return <span className={cn("font-semibold", className)}>{children}</span>;
  const source = `${pathname}${search ? `?${search}` : ""}`;
  const href = pathname === "/accounts" && !search
    ? accountPath
    : `${accountPath}?${new URLSearchParams({ returnTo: source })}`;

  return (
    <Link
      href={href}
      prefetch={false}
      className={cn("font-semibold text-foreground no-underline hover:text-primary focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring", className)}
      onClick={(event) => event.stopPropagation()}
    >
      {children}
    </Link>
  );
}
