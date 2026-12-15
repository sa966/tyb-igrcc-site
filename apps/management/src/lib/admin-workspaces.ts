export const ADMIN_WORKSPACES = [
  {
    id: "members",
    label: "Members",
    pages: [
      { label: "Accounts", href: "/accounts" },
      { label: "Memberships", href: "/memberships" },
      { label: "Handicap requests", href: "/handicap-requests" },
      { label: "Account deletions", href: "/account-deletions" },
      { label: "Roles", href: "/roles" },
    ],
  },
  {
    id: "finance",
    label: "Finance",
    pages: [
      { label: "Payments", href: "/payments" },
      { label: "Wallet", href: "/wallet" },
      { label: "Financial report", href: "/payments/reports" },
      { label: "Payment setup", href: "/payments/infrastructure" },
    ],
  },
  {
    id: "communications",
    label: "Communications",
    pages: [
      { label: "Club news", href: "/club-news" },
      { label: "Notifications", href: "/broadcast" },
      { label: "Email", href: "/broadcast/email" },
      { label: "Notification templates", href: "/notification-templates" },
    ],
  },
] as const;

export function adminWorkspaceForPath(pathname: string) {
  return ADMIN_WORKSPACES.find(({ pages }) =>
    pages.some(({ href }) => pathname === href || pathname.startsWith(`${href}/`)),
  );
}
