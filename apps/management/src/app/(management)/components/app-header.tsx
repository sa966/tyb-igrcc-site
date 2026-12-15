"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { formatDistanceToNow } from "date-fns";
import {
  AlertTriangle,
  Bell,
  ExternalLink,
  BarChart3,
  Grid2x2,
  LifeBuoy,
  Loader2,
  LogOut,
  Menu,
  Settings,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { logout } from "@/api/agents/auth";
import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownLabel,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import { useSidebar } from "@/contexts/sidebar-context";
import { cn } from "@/lib/utils";
import { useNotifications } from "@/hooks/api/use-notifications";
import { STAFF_ALERT_EVENT } from "@/hooks/use-staff-alerts";
import { useMe } from "@/hooks/use-me";
import { useMyAccess } from "@/hooks/use-access";
import { canAccessRoute } from "@/lib/roles";
import { APP_STRINGS } from "@/constants";

const formatNotificationTime = (date: string | Date | null) => {
  if (!date) return "";
  try {
    const parsed = typeof date === "string" ? new Date(date) : date;
    if (Number.isNaN(parsed.getTime())) {
      return "Just now";
    }
    return formatDistanceToNow(parsed, { addSuffix: true });
  } catch {
    return "Just now";
  }
};

const isSupportNotification = (type: string) => type.startsWith("support_");

// The API addresses staff support notifications as "/support/<id>"; the
// inbox lives at /support-requests (/support is the public help page).
const toConsoleUrl = (actionUrl: string): string =>
  actionUrl.startsWith("/support/") ? `/support-requests/${actionUrl.slice("/support/".length)}` : actionUrl;

const ICON_BUTTON =
  "inline-flex size-9 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground";

export function AppHeader(): React.ReactElement {
  const router = useRouter();
  const { toggle, isOpen } = useSidebar();
  const { account, fullName, initials } = useMe();
  const { data: access } = useMyAccess();
  const { notifications, isLoading, error, refresh } = useNotifications();
  const [isHydrated, setIsHydrated] = useState(false);
  useEffect(() => {
    const onAlert = () => void refresh();
    window.addEventListener(STAFF_ALERT_EVENT, onAlert);
    return () => window.removeEventListener(STAFF_ALERT_EVENT, onAlert);
  }, [refresh]);

  useEffect(() => {
    setIsHydrated(true);
  }, []);

  const displayName = isHydrated ? fullName ?? account?.username ?? "Golfer" : "Golfer";
  const unreadCount = useMemo(
    () => notifications.filter((notification) => !notification.isRead).length,
    [notifications],
  );

  const handleLogout = async () => {
    try {
      await logout();
    } catch (error) {
      console.error("[Logout]", error);
    } finally {
      toast.success("Signed out", {
      });
      router.push("/login");
    }
  };

  return (
    <header className="material-bar sticky top-0 z-30">
      <div className="flex h-12 items-center justify-between gap-3 px-4 md:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            className={cn(ICON_BUTTON, "lg:hidden")}
            onClick={toggle}
            aria-label="Toggle navigation"
            aria-expanded={isOpen}
            aria-controls="management-sidebar-mobile"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold tracking-tight text-foreground lg:hidden">
            {APP_STRINGS.organizationShortName}
          </span>
        </div>

        <div className="flex items-center gap-1">
          <Link
            href="/scoreboard"
            target="_blank"
            rel="noopener noreferrer"
            prefetch={false}
            className={ICON_BUTTON}
            title="Scoreboard"
            aria-label="Open the scoreboard"
          >
            <Grid2x2 className="size-4" />
          </Link>

          <Link href="/dashboard/app-statistics" prefetch={false} className={ICON_BUTTON} title="App statistics" aria-label="App statistics">
            <BarChart3 className="size-4" />
          </Link>

          <AppDropdown onOpenChange={(open) => open && void refresh()}>
            <AppDropdownTrigger asChild>
              <button
                type="button"
                className={cn(ICON_BUTTON, "relative")}
                title="Notifications"
                aria-label="View notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 ? (
                  <span className="absolute right-1.5 top-1.5 inline-flex size-2 rounded-full bg-emerald-500" />
                ) : null}
              </button>
            </AppDropdownTrigger>
            <AppDropdownContent className="w-[30rem]">
              <div className="flex items-center justify-between border-b border-border px-4 py-3">
                <p className="text-sm font-semibold text-foreground">Notifications</p>
              </div>

              <div className="mt-2 max-h-[45rem] space-y-1 overflow-y-auto px-2 pb-2">
                {isLoading ? (
                  <div className="flex items-center justify-center gap-2 rounded-md bg-muted px-4 py-6 text-sm text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Loading notifications...
                  </div>
                ) : error ? (
                  <div className="rounded-md bg-red-50 px-4 py-6 text-sm text-red-700">
                    {error}
                  </div>
                ) : notifications.length === 0 ? (
                  <div className="rounded-md bg-muted px-4 py-6 text-sm text-muted-foreground">
                    No new notifications.
                  </div>
                ) : (
                  notifications.map((notification) => (
                    <AppDropdownItem
                      key={notification.id}
                      className={cn(
                        "flex flex-col items-start gap-1.5 whitespace-normal rounded-md px-3 py-2.5",
                        notification.isRead
                          ? "text-muted-foreground"
                          : "bg-muted text-foreground",
                      )}
                    >
                      <span className="text-sm font-semibold text-foreground">
                        {notification.title}
                      </span>
                      <span className="text-sm text-muted-foreground">
                        {notification.message}
                      </span>
                      {notification.payload ? (
                        <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs font-medium text-muted-foreground">
                          {"payment_amount" in notification.payload && notification.payload.payment_amount ? (
                            <span>
                              Amount:{" "}
                              <span className="text-foreground">
                                {String(notification.payload.payment_amount)}
                              </span>
                            </span>
                          ) : null}
                          {"payment_reference" in notification.payload &&
                          notification.payload.payment_reference ? (
                            <span>
                              Ref:{" "}
                              <span className="text-foreground">
                                {String(notification.payload.payment_reference)}
                              </span>
                            </span>
                          ) : null}
                        </div>
                      ) : null}
                      <span className="text-xs font-medium text-muted-foreground">
                        {formatNotificationTime(notification.createdAt)}
                      </span>
                      {notification.actionUrl &&
                      (notification.isActionRequired || isSupportNotification(notification.type)) ? (
                        <Link
                          href={toConsoleUrl(notification.actionUrl)}
                          prefetch={false}
                          className="mt-1 inline-flex items-center gap-2 rounded-md border border-border px-3 py-1.5 text-xs font-medium text-foreground transition hover:bg-muted"
                        >
                          {isSupportNotification(notification.type) ? (
                            <LifeBuoy className="h-3.5 w-3.5" />
                          ) : (
                            <AlertTriangle className="h-3.5 w-3.5" />
                          )}
                          {isSupportNotification(notification.type) ? "Open request" : "Action required"}
                          <ExternalLink className="h-3.5 w-3.5" />
                        </Link>
                      ) : null}
                    </AppDropdownItem>
                  ))
                )}
              </div>
            </AppDropdownContent>
          </AppDropdown>

          <AppDropdown>
            <AppDropdownTrigger asChild>
              <button
                type="button"
                className="ml-1 inline-flex items-center rounded-full transition hover:opacity-80"
                aria-label="Open profile menu"
                title={displayName}
              >
                <span className="relative flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-full border border-border bg-muted">
                  {isHydrated && account?.profileImageUrl ? (
                    <Image
                      src={account.profileImageUrl}
                      alt={displayName}
                      fill
                      className="object-cover"
                    />
                  ) : (
                    <span className="text-xs font-semibold text-foreground">
                      {isHydrated ? initials ?? "TY" : "TY"}
                    </span>
                  )}
                </span>
              </button>
            </AppDropdownTrigger>
            <AppDropdownContent className="w-[14rem]">
              <AppDropdownLabel>
                {account?.membershipNumber
                  ? `Member #${account.membershipNumber}`
                  : "Account"}
              </AppDropdownLabel>
              <div className="px-4 pb-3 text-sm">
                <p className="text-base font-semibold text-foreground">{displayName}</p>
                {account?.email ? (
                  <p className="mt-1 text-xs text-muted-foreground">{account.email}</p>
                ) : null}
              </div>
              <AppDropdownSeparator />
              {isHydrated && canAccessRoute(access, "/settings") ? (
              <AppDropdownItem
                className="flex items-center gap-2 text-sm font-medium text-foreground"
                onSelect={() => router.push("/settings")}
              >
                <Settings className="h-4 w-4" />
                Settings
              </AppDropdownItem>
              ) : null}
              <AppDropdownItem
                className="flex items-center gap-2 text-sm font-medium text-red-600 hover:bg-red-50 focus:bg-red-50"
                data-variant="destructive"
                onSelect={(event) => {
                  event.preventDefault();
                  void handleLogout();
                }}
              >
                <LogOut className="h-4 w-4" />
                Logout
              </AppDropdownItem>
            </AppDropdownContent>
          </AppDropdown>
        </div>
      </div>
    </header>
  );
}