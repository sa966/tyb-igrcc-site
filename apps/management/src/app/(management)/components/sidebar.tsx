"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronDown,
  ChevronFirst,
  ChevronLast,
  CreditCard,
  FileText,
  Flag,
  LifeBuoy,
  LayoutDashboard,
  Newspaper,
  Settings2,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useEffect, useMemo, useState, type ReactElement } from "react";

import { APP_ASSETS, APP_STRINGS } from "@/constants/app-strings";
import { VERSION_STRING } from "@/constants/version";
import { cn } from "@/lib/utils";
import { ADMIN_WORKSPACES } from "@/lib/admin-workspaces";
import { GOLF_OPERATION_PATHS } from "@/lib/golf-operations";
import { useMe } from "@/hooks/use-me";
import { canAccessRoute, isConsoleRole } from "@/lib/roles";
import { useMyAccess } from "@/hooks/use-access";
import { useSidebar } from "@/contexts/sidebar-context";
import { useOpenSupportCount } from "@/hooks/api/use-support-requests";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const SIDEBAR_LINK = "relative flex w-full items-center gap-3 rounded-md px-3 py-1.5 text-[13px] font-medium text-sidebar-foreground transition-colors hover:bg-sidebar-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring";
const SIDEBAR_ACTIVE_LINK = "bg-sidebar-accent font-semibold text-white before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-sidebar-ring";

type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  badge?: string;
  openInNewWindow?: boolean;
  /** Other pages this item stands for (merged pages shown as its tabs). */
  alsoHrefs?: string[];
};

type NavGroup = { id: string; label?: string; items: NavItem[] };

const WORKSPACE_ICONS = { members: Users, finance: CreditCard, communications: Newspaper };

const NAV_GROUPS: NavGroup[] = [
  {
    id: "overview",
    label: "Overview",
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
      { label: "Support", href: "/support-requests", icon: LifeBuoy },
    ],
  },
  {
    id: "golf",
    items: [
      { label: "Golf operations", href: GOLF_OPERATION_PATHS[0], icon: Flag, alsoHrefs: GOLF_OPERATION_PATHS.slice(1) },
    ],
  },
  {
    id: "workspaces",
    items: ADMIN_WORKSPACES.map(({ id, label, pages }) => ({
      label,
      href: pages[0].href,
      alsoHrefs: pages.slice(1).map(({ href }) => href),
      icon: WORKSPACE_ICONS[id],
    })),
  },
  {
    id: "setup",
    label: "Club setup",
    items: [{ label: "Legal Pages", href: "/legal-pages", icon: FileText }],
  },
];

/** Every path a nav item stands for -> that item's href. */
const HREF_OF = new Map(NAV_GROUPS.flatMap((g) => g.items.flatMap((i) => [i.href, ...(i.alsoHrefs ?? [])].map((h) => [h, i.href] as const))));
const ALL_HREFS = [...HREF_OF.keys()];

/** The sidebar item represented by the longest matching path. */
function activeHrefFor(pathname: string): string | null {
  let best: string | null = null;
  for (const href of ALL_HREFS) {
    if (pathname === href || pathname.startsWith(`${href}/`)) {
      if (!best || href.length > best.length) best = href;
    }
  }
  return best ? HREF_OF.get(best) ?? best : null;
}

const COLLAPSED_GROUPS_KEY = "tyb.sidebar.collapsedGroups.v2";

// Until someone folds/unfolds a group themselves, only Golf operations is open.
const DEFAULT_COLLAPSED_GROUPS = NAV_GROUPS.map((g) => g.id).filter((id) => id !== "golf");

function readCollapsedGroups(): string[] {
  try {
    const raw = window.localStorage.getItem(COLLAPSED_GROUPS_KEY);
    if (raw === null) return DEFAULT_COLLAPSED_GROUPS;
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === "string") : DEFAULT_COLLAPSED_GROUPS;
  } catch {
    return DEFAULT_COLLAPSED_GROUPS;
  }
}

// Which links each role sees comes from the shared role -> routes map in
// src/lib/roles.ts -- the same map the layout's redirect guard uses, so a
// visible link always leads to a page the role is allowed to stay on.

type SidebarPanelProps = {
  onNavigate?: () => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  showCollapseToggle?: boolean;
  // Read server-side from the account cookie (see layout.tsx) and used as
  // the fallback until useMe()'s client-side query resolves. Both read the
  // same cookie, so the server-rendered HTML and the client's first render
  // already agree -- no post-hydration flash from a generic nav to the real
  // one.
  initialAccountType?: string;
};

function SidebarPanel({
  onNavigate,
  isCollapsed,
  onToggleCollapse,
  showCollapseToggle = true,
  initialAccountType,
}: SidebarPanelProps): ReactElement {
  const pathname = usePathname();
  const { account } = useMe();

  const accountType = account?.accountType ?? initialAccountType;
  const { data: access } = useMyAccess(isConsoleRole(accountType));
  const canSeeSettings = canAccessRoute(access, "/settings");
  const canSeeSupport = canAccessRoute(access, "/support-requests");
  const openSupportCount = useOpenSupportCount(canSeeSupport).data ?? 0;
  const visibleGroups = useMemo(
    () =>
      NAV_GROUPS.map((group) => ({
        ...group,
        items: group.items
          // A merged item shows if any of its pages is open to the user, and
          // links to the first one that is.
          .flatMap((item) => {
            const open = [item.href, ...(item.alsoHrefs ?? [])].find((h) => canAccessRoute(access, h));
            return open ? [{ ...item, href: open, key: item.href }] : [];
          })
          .map((item) =>
            item.href === "/support-requests" && openSupportCount > 0
              ? { ...item, badge: openSupportCount > 99 ? "99+" : String(openSupportCount) }
              : item,
          ),
      })).filter((group) => group.items.length > 0),
    [access, openSupportCount],
  );
  const activeHref = activeHrefFor(pathname ?? "");

  // Groups the user folded away (remembered per browser). The group holding
  // the current page always shows.
  const [collapsedGroups, setCollapsedGroups] = useState<string[]>(DEFAULT_COLLAPSED_GROUPS);
  useEffect(() => {
    setCollapsedGroups(readCollapsedGroups());
  }, []);
  const toggleGroup = (id: string) => {
    setCollapsedGroups((current) => {
      const next = current.includes(id) ? current.filter((g) => g !== id) : [...current, id];
      try {
        window.localStorage.setItem(COLLAPSED_GROUPS_KEY, JSON.stringify(next));
      } catch {
        // Storage unavailable (private mode): the toggle still works for this visit.
      }
      return next;
    });
  };

  const renderNavLink = (item: NavItem & { key?: string }) => {
    const isActive = (item.key ?? item.href) === activeHref;
    const Icon = item.icon;
    // next/link: client-side navigation keeps the loaded permissions (a
    // plain <a> reloaded the app and the sidebar emptied until they refetched).
    const link = (
      <Link
        href={item.href}
        target={item.openInNewWindow ? "_blank" : undefined}
        rel={item.openInNewWindow ? "noopener noreferrer" : undefined}
        onClick={() => onNavigate?.()}
        className={cn(
          SIDEBAR_LINK,
          isCollapsed && "justify-center px-0 py-2",
          isActive && SIDEBAR_ACTIVE_LINK,
        )}
        aria-label={item.label}
        aria-current={isActive ? "page" : undefined}
      >
        <Icon className="h-4 w-4 shrink-0" />
        {!isCollapsed ? <span className="truncate">{item.label}</span> : null}
        {isCollapsed && item.badge ? (
          <span className="absolute right-3 top-1.5 h-2 w-2 rounded-full bg-sidebar-ring" aria-hidden />
        ) : null}
        {!isCollapsed && item.badge ? (
          <span className="ml-auto rounded-full bg-sidebar-accent px-2 py-0.5 text-xs font-medium text-sidebar-foreground">
            {item.badge}
          </span>
        ) : null}
      </Link>
    );

    if (!isCollapsed) return link;
    return (
      <Tooltip key={item.href}>
        <TooltipTrigger asChild>{link}</TooltipTrigger>
        <TooltipContent side="right">{item.label}</TooltipContent>
      </Tooltip>
    );
  };

  return (
    <TooltipProvider delayDuration={150}>
      <div
        data-management-sidebar-panel=""
        className={cn(
          "flex h-full flex-col border-r border-sidebar-border text-sidebar-foreground",
          isCollapsed ? "w-20 px-3 py-5" : "w-60 px-3 py-5",
        )}
      >
        <div
          className={cn(
            "flex items-center gap-3 px-1",
            isCollapsed ? "flex-col gap-3" : "justify-between",
          )}
        >
          <Link
            href="/dashboard"
            className={cn("flex items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring", isCollapsed && "justify-center")}
          >
            <span className="relative flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-sidebar-border bg-white">
              <Image
                src={APP_ASSETS.logo}
                alt={`${APP_STRINGS.organizationShortName} logo`}
                fill
                sizes="40px"
                className="object-contain"
                priority
              />
            </span>
            {!isCollapsed ? (
              <span className="text-sm font-semibold tracking-tight text-sidebar-foreground">
                {APP_STRINGS.organizationShortName}
              </span>
            ) : null}
          </Link>

          {showCollapseToggle ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-sidebar-foreground transition-colors hover:bg-sidebar-accent focus-visible:outline-2 focus-visible:outline-sidebar-ring"
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isCollapsed ? (
                <ChevronLast className="h-4 w-4" />
              ) : (
                <ChevronFirst className="h-4 w-4" />
              )}
            </button>
          ) : null}
        </div>

        <nav className="-mx-1 mt-5 flex min-h-0 flex-1 flex-col overflow-y-auto px-1 pb-2">
          {visibleGroups.map((group, index) => {
            const holdsActive = group.items.some((item) => item.key === activeHref);
            const isFolded = Boolean(group.label) && !isCollapsed && collapsedGroups.includes(group.id) && !holdsActive;
            return (
              <div key={group.id} className={cn(index > 0 && (isCollapsed ? "mt-2 border-t border-sidebar-border pt-2" : "mt-4"))}>
                {!isCollapsed && group.label ? (
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.id)}
                    className="mb-1 flex w-full items-center justify-between rounded px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-sidebar-accent-foreground transition-colors hover:text-sidebar-foreground focus-visible:outline-2 focus-visible:outline-sidebar-ring"
                    aria-expanded={!isFolded}
                  >
                    <span>{group.label}</span>
                    <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", isFolded && "-rotate-90")} />
                  </button>
                ) : null}
                {!isFolded ? (
                  <div className="flex flex-col gap-0.5">
                    {group.items.map((item) => (
                      <div key={item.href}>{renderNavLink(item)}</div>
                    ))}
                  </div>
                ) : null}
              </div>
            );
          })}
        </nav>

        <div className="mt-2 border-t border-sidebar-border pt-3">
          {canSeeSettings ? (
            <Link
              href="/settings"
              onClick={() => onNavigate?.()}
              className={cn(
                SIDEBAR_LINK,
                pathname?.startsWith("/settings") && SIDEBAR_ACTIVE_LINK,
                isCollapsed && "justify-center px-0 py-2",
              )}
              aria-label="Settings"
              aria-current={pathname?.startsWith("/settings") ? "page" : undefined}
            >
              <Settings2 className="h-4 w-4 shrink-0" />
              {!isCollapsed ? <span>Settings</span> : null}
            </Link>
          ) : null}
        </div>

        <div
          className={cn(
            "mt-2 px-3 text-xs text-sidebar-accent-foreground",
            isCollapsed && "px-0 text-center",
          )}
        >
          {isCollapsed ? (
            <span>v{VERSION_STRING}</span>
          ) : (
            <span>
              {APP_STRINGS.organizationShortName} · v{VERSION_STRING}
            </span>
          )}
        </div>
      </div>
    </TooltipProvider>
  );
}

type SidebarProps = {
  initialAccountType?: string;
};

export default function Sidebar({ initialAccountType }: SidebarProps): ReactElement {
  const { isOpen, close, isCollapsed, toggleCollapse } = useSidebar();

  return (
    <>
      <aside
        id="management-sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-40 hidden lg:flex",
          isCollapsed ? "w-20" : "w-60",
        )}
      >
        <SidebarPanel
          isCollapsed={isCollapsed}
          onToggleCollapse={toggleCollapse}
          initialAccountType={initialAccountType}
        />
      </aside>

      <div
        className={cn(
          "fixed inset-0 z-50 flex lg:hidden",
          isOpen ? "pointer-events-auto" : "pointer-events-none",
        )}
        aria-hidden={!isOpen}
      >
        <div
          className={cn(
            "absolute inset-0 bg-black/50 transition-opacity duration-300 ease-fluid",
            isOpen ? "opacity-100" : "opacity-0",
          )}
          onClick={close}
        />

        <aside
          id="management-sidebar-mobile"
          className={cn(
            // Flush to the left edge, sliding in from the left; reduced motion
            // swaps the slide for a fade.
            "relative flex h-full w-60 max-w-[85vw] transform shadow-xl transition-[translate,opacity] duration-300 ease-fluid motion-reduce:translate-x-0",
            isOpen ? "translate-x-0 opacity-100" : "-translate-x-full opacity-100 motion-reduce:opacity-0",
          )}
        >
          <SidebarPanel
            isCollapsed={false}
            onNavigate={close}
            onToggleCollapse={() => {}}
            showCollapseToggle={false}
            initialAccountType={initialAccountType}
          />
        </aside>
      </div>
    </>
  );
}