"use client";
import Link from "next/link";
import { useUrlState } from "@/hooks/use-url-state";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ArrowLeft, ChevronDown, HandCoins, Mail } from "lucide-react";
import { toast } from "sonner";

import { EmptyState, LoadingState, Panel } from "@/components/ops/panel";
import { StatusDot, TabNav, humanize, toneFor } from "@/components/ops/page-kit";
import { DetailHeader } from "@/components/ops/detail-header";
import { PROTECTED_PREFIXES } from "@/constants";
import { canAccessRoute, resourceForPath, safeRedirectPath } from "@/lib/roles";
import { Button } from "@/components/ui/button";
import { ConfirmShell } from "@/components/ui/app-dialog";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import { ComposeEmailDialog } from "@/components/mail/ComposeEmailDialog";
import { AssignMembershipDialog } from "./AssignMembershipDialog";
import { ResetPasswordDialog } from "../ResetPasswordDialog";
import { LinkMembershipDialog } from "../LinkMembershipDialog";
import { ContactPanel } from "./ContactPanel";
import { DeletionPanel } from "./DeletionPanel";
import { SessionsPanel } from "./SessionsPanel";
import { RolePanel } from "./RolePanel";
import { formatDateSafe } from "@/lib/dates";
import { getErrorMessage } from "@/lib/errors";
import { useMe } from "@/hooks/use-me";
import {
  useAccountBookings,
  useAccountMemberships,
  useAccountPayments,
  useAccountProfile,
  useAccountRounds,
  useAccountStats,
  useDeleteAccount,
  useSetRepositoryLock,
  useUpdateAccount,
} from "@/hooks/api/use-accounts";
import { useAccountTournamentRegistrations } from "@/hooks/api/use-tournaments";
import { useBulkRemoveMembership } from "@/hooks/api/use-memberships";
import {
  useAdminWalletBalance,
  useAdminWalletTransactions,
} from "@/hooks/api/use-wallet";
import { WalletAdjustmentDialog } from "../../wallet/WalletAdjustmentDialog";
import { formatCurrency, formatDateTime } from "../../wallet/wallet-utils";
import { useCanManage, useMyAccess } from "@/hooks/use-access";

const date = (value?: string | null) => formatDateSafe(value, "d MMM yyyy", "—");

type Tab = "overview" | "activity" | "money" | "access";
const TABS_KEYS: readonly Tab[] = ["overview", "activity", "money", "access"];

/** Label / value lines inside a section. */
function Rows({ rows }: { rows: Array<[string, ReactNode]> }) {
  return (
    <dl className="divide-y divide-border">
      {rows.map(([label, value]) => (
        <div key={label} className="grid grid-cols-[minmax(6.5rem,0.85fr)_minmax(0,1.15fr)] items-start gap-3 px-4 py-3">
          <dt className="text-sm text-muted-foreground">{label}</dt>
          <dd className="min-w-0 break-words text-sm text-foreground">{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

type Item = { key: string; title: ReactNode; meta?: ReactNode; end?: ReactNode };

/** A short list: what it is on the left, status/amount/date on the right. */
function Items({ items, empty, limit = 8 }: { items: Item[]; empty: string; limit?: number }) {
  if (items.length === 0) return <EmptyState label={empty} />;
  return (
    <ul className="divide-y divide-border">
      {items.slice(0, limit).map((item) => (
        <li key={item.key} className="flex items-center justify-between gap-4 px-4 py-2.5">
          <div className="min-w-0">
            <p className="truncate text-sm text-foreground">{item.title}</p>
            {item.meta ? <p className="truncate text-xs text-muted-foreground">{item.meta}</p> : null}
          </div>
          {item.end ? <div className="shrink-0 text-right text-sm">{item.end}</div> : null}
        </li>
      ))}
    </ul>
  );
}

export function AccountDetailClient({ accountId }: { accountId: string }) {
  const canManage = useCanManage("accounts");
  const canManageWallet = useCanManage("wallet");
  const canEmail = useCanManage("broadcasts");
  const canManageMembership = useCanManage(["accounts", "memberships"]);
  const repositoryLock = useSetRepositoryLock(accountId);
  const router = useRouter();
  const { account: me } = useMe();
  const { data: myAccess } = useMyAccess();

  const [tab, setTab] = useUrlState<Tab>("tab", "overview", TABS_KEYS, "push");
  const search = useSearchParams();
  const returnTo = safeRedirectPath(search.get("returnTo"));
  const source = returnTo?.split(/[?#]/)[0];
  const canReturn = source && source !== `/accounts/${accountId}` &&
    PROTECTED_PREFIXES.some((prefix) => source === prefix || source.startsWith(`${prefix}/`)) &&
    canAccessRoute(myAccess, source);
  const backHref = canReturn && returnTo ? returnTo : "/accounts";
  const backResource = canReturn && myAccess ? resourceForPath(myAccess, source) : null;
  const backLabel = source === "/payments/reports" && canReturn
    ? "Financial reports"
    : myAccess?.resources.find(({ key }) => key === backResource)?.label ?? "Accounts";

  const profileQuery = useAccountProfile(accountId);
  const statsQuery = useAccountStats(accountId);
  const roundsQuery = useAccountRounds(tab === "activity" ? accountId : undefined);
  const bookingsQuery = useAccountBookings(tab === "activity" ? accountId : undefined);
  const membershipsQuery = useAccountMemberships(accountId);
  const paymentsQuery = useAccountPayments(tab === "money" ? accountId : undefined);
  const tournamentsQuery = useAccountTournamentRegistrations(tab === "activity" ? accountId : undefined);
  const walletBalanceQuery = useAdminWalletBalance(accountId);
  const walletTransactionsQuery = useAdminWalletTransactions(tab === "money" ? accountId : undefined);

  const updateMutation = useUpdateAccount();
  const deleteMutation = useDeleteAccount();
  const removeMembershipMutation = useBulkRemoveMembership();

  const [walletDialog, setWalletDialog] = useState<"credit" | "debit" | null>(null);
  const [emailOpen, setEmailOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(false);
  const [pendingReset, setPendingReset] = useState(false);
  const [pendingRemoveMembership, setPendingRemoveMembership] = useState(false);
  const [membershipDialog, setMembershipDialog] = useState<"assign" | "link" | null>(null);

  const profile = profileQuery.data;
  const stats = statsQuery.data ?? null;
  const membership = profile?.membership ?? null;
  const isActive = profile?.isActive !== false;
  const isSelf = Boolean(me?.id && me.id === accountId);
  const name = profile
    ? [profile.title, profile.firstName, profile.lastName].filter(Boolean).join(" ") || profile.email || "No name"
    : "Account";
  const tybid = (profile as unknown as { tybid?: string | null } | null)?.tybid;

  const setActive = (next: boolean) =>
    updateMutation.mutate(
      { accountId, payload: { isActive: next } },
      {
        onSuccess: () => toast.success(next ? "Account reactivated" : "Account deactivated"),
        onError: (error) => toast.error(getErrorMessage(error)),
      },
    );

  const deleteAccount = () =>
    deleteMutation.mutate(accountId, {
      onSuccess: () => {
        toast.success("Account deleted");
        router.replace(backHref);
      },
      onError: (error) => {
        toast.error(getErrorMessage(error));
        setPendingDelete(false);
      },
    });

  const removeMembership = () =>
    removeMembershipMutation.mutate(
      { account_ids: [accountId] },
      {
        onSuccess: () => {
          toast.success("Membership removed");
          setPendingRemoveMembership(false);
          void membershipsQuery.refetch();
          void profileQuery.refetch();
        },
        onError: (error) => toast.error(getErrorMessage(error)),
      },
    );

  const back = (
    <Link href={backHref} replace className="inline-flex items-center gap-1 hover:text-foreground">
      <ArrowLeft className="size-3.5" /> {backLabel}
    </Link>
  );

  if (!profile) {
    return (
      <div className="flex flex-col gap-6">
        <DetailHeader back={back} title={profileQuery.isLoading ? "Account" : profileQuery.isError ? "Couldn’t load account" : "Account not found"} />
        {profileQuery.isLoading ? <LoadingState /> : profileQuery.isError ? (
          <Button variant="outline" className="w-fit" onClick={() => void profileQuery.refetch()}>Try again</Button>
        ) : null}
      </div>
    );
  }

  const canManageAccount = canManage && !isSelf &&
    (myAccess?.is_admin || !["admin", "staff", "dev"].includes(profile.accountType ?? ""));
  const hasMenu = canManageMembership || canManageAccount;
  const balance = walletBalanceQuery.isLoading
    ? "…"
    : walletBalanceQuery.isError ? "Unavailable" : formatCurrency(walletBalanceQuery.data?.balance, walletBalanceQuery.data?.currency);

  return (
    <div className="flex flex-col gap-6">
      <DetailHeader
        back={back}
        title={name}
        identity={profile.profileImageUrl ? (
          <Dialog>
            <DialogTrigger asChild>
              <button
                type="button"
                aria-label={`View ${name}'s photo`}
                className="shrink-0 cursor-zoom-in rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={profile.profileImageUrl} alt="" className="size-16 rounded-full object-cover sm:size-20" />
              </button>
            </DialogTrigger>
            <DialogContent className="w-auto max-w-[min(90vw,40rem)] border-0 bg-transparent p-0 shadow-none sm:max-w-[min(90vw,40rem)]">
              <DialogTitle className="sr-only">{name}</DialogTitle>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={profile.profileImageUrl} alt={name} className="max-h-[85vh] w-full rounded-lg object-contain" />
            </DialogContent>
          </Dialog>
        ) : (
          <span className="flex size-16 shrink-0 items-center justify-center rounded-full bg-primary/10 text-lg font-semibold text-primary sm:size-20">
            {(name.match(/\b\w/g) ?? ["?"]).slice(0, 2).join("").toUpperCase()}
          </span>
        )}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <StatusDot tone={isActive ? "good" : "muted"}>{isActive ? "Active" : "Deactivated"}</StatusDot>
            <span>{humanize(profile.accountType)}</span>
            {profile.membershipNumber ? <span className="font-mono">{profile.membershipNumber}</span> : null}
            {profile.createdAt ? <span>Joined {date(profile.createdAt)}</span> : null}
          </span>
        }
        actions={
          <>
            {canEmail && profile.email ? (
              <Button variant="outline" onClick={() => setEmailOpen(true)}>
                <Mail className="size-4" /> Email
              </Button>
            ) : null}
            {hasMenu ? (
              <AppDropdown>
                <AppDropdownTrigger asChild>
                  <Button variant="outline">
                    More <ChevronDown className="size-4" />
                  </Button>
                </AppDropdownTrigger>
                <AppDropdownContent align="end" className="w-56">
                  {canManageMembership ? (
                    <>
                      {!profile.isMember ? (
                        <AppDropdownItem onSelect={() => setMembershipDialog("link")}>Link club membership</AppDropdownItem>
                      ) : null}
                      <AppDropdownItem onSelect={() => setMembershipDialog("assign")}>
                        {profile.isMember ? "Change plan" : "New membership plan"}
                      </AppDropdownItem>
                      {membership || (membershipsQuery.data ?? []).length > 0 ? (
                        <AppDropdownItem
                          className="text-destructive focus:text-destructive"
                          onSelect={() => setPendingRemoveMembership(true)}
                        >
                          Remove membership
                        </AppDropdownItem>
                      ) : null}
                    </>
                  ) : null}
                  {canManageAccount ? (
                    <>
                      {canManageMembership ? <AppDropdownSeparator /> : null}
                      <AppDropdownItem onSelect={() => setPendingReset(true)}>Reset password</AppDropdownItem>
                      {myAccess?.is_admin ? (
                        <AppDropdownItem disabled={updateMutation.isPending} onSelect={() => setActive(!isActive)}>
                          {isActive ? "Deactivate account" : "Reactivate account"}
                        </AppDropdownItem>
                      ) : null}
                      <AppDropdownItem
                        className="text-destructive focus:text-destructive"
                        onSelect={() => setPendingDelete(true)}
                      >
                        Delete account
                      </AppDropdownItem>
                    </>
                  ) : null}
                </AppDropdownContent>
              </AppDropdown>
            ) : null}
          </>
        }
      >
        <dl className="grid grid-cols-2 gap-y-3 px-5 py-4 sm:grid-cols-4 sm:px-6">
          {[
            ["Wallet balance", balance],
            ["Membership", profile.isMember ? humanize(membership?.status ?? "active") : membership?.endDate ? "Lapsed" : "None"],
            ["Handicap", profile.handicap != null ? Number(profile.handicap).toFixed(1) : "—"],
            ["Rounds played", stats?.totalRounds ?? "—"],
          ].map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="mt-1 text-base font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </DetailHeader>

      <TabNav
        label="Account sections"
        value={tab}
        onChange={(v) => setTab(v as Tab)}
        tabs={[
          { label: "Overview", value: "overview" },
          { label: "Activity", value: "activity" },
          { label: "Money", value: "money" },
          { label: "Access", value: "access" },
        ]}
      />

      {tab === "overview" ? (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Panel title="Profile">
            <Rows
              rows={[
                ["Email", profile.email ? `${profile.email}${profile.isVerified ? "" : " · unverified"}` : "—"],
                ["Phone", profile.phoneNumber ?? "—"],
                ["Username", profile.username ? `@${profile.username}` : "—"],
                ["Booking rate", bookingRateLabel(profile.bookingRate)],
                [
                  "Repository profile",
                  profile.repositoryLocked == null ? "—" : (
                    <span key="repo" className="inline-flex items-center gap-2">
                      {profile.repositoryLocked ? "Locked" : "Editable"}
                      {canManageMembership ? (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 px-2 text-xs"
                          disabled={repositoryLock.isPending}
                          onClick={() =>
                            repositoryLock.mutate(!profile.repositoryLocked, {
                              onSuccess: () => toast.success(profile.repositoryLocked ? "Repository profile unlocked" : "Repository profile locked"),
                              onError: (e) => toast.error(getErrorMessage(e, "Couldn't change the repository lock.")),
                            })
                          }
                        >
                          {profile.repositoryLocked ? "Unlock" : "Lock"}
                        </Button>
                      ) : null}
                    </span>
                  ),
                ],
                ["Last updated", date(profile.updatedAt)],
              ]}
            />
          </Panel>
          <Panel title="Membership">
            {membership ? (
              <Rows
                rows={[
                  ["Plan", membership.plan?.planName ?? "—"],
                  ["Status", <StatusDot key="s" tone={toneFor(membership.status)}>{humanize(membership.status)}</StatusDot>],
                  ["Membership ID", membership.membershipNumber ?? "—"],
                  ["Runs", `${date(membership.startDate)} – ${date(membership.endDate)}`],
                ]}
              />
            ) : (
              <EmptyState label="Not a member." />
            )}
            {(membershipsQuery.data ?? []).length > 1 ? (
              <div className="border-t border-border">
                <p className="px-4 pt-3 text-xs font-medium text-muted-foreground">History</p>
                <Items
                  empty=""
                  items={(membershipsQuery.data ?? []).map((m) => ({
                    key: m.id,
                    title: m.plan?.plan_name ?? "Membership",
                    meta: m.start_date ? m.start_date.slice(0, 4) : undefined,
                    end: <StatusDot tone={toneFor(m.status)}>{m.display_status ?? humanize(m.status)}</StatusDot>,
                  }))}
                />
              </div>
            ) : null}
          </Panel>
        </div>
      ) : null}

      {tab === "activity" ? (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Panel title="Bookings">
            <Items
              empty="No bookings yet."
              items={(bookingsQuery.data ?? []).map((b) => ({
                key: b.id,
                title: b.tee_date ? `${date(b.tee_date)} · ${String(b.tee_time ?? "").slice(0, 5)}` : "Tee time",
                meta: [b.booking_reference, b.players_count ? `${b.players_count} players` : null].filter(Boolean).join(" · "),
                end: <StatusDot tone={toneFor(b.booking_status ?? b.status)}>{humanize(b.booking_status ?? b.status)}</StatusDot>,
              }))}
            />
          </Panel>
          <Panel title="Rounds">
            <Items
              empty="No rounds yet."
              items={(roundsQuery.data ?? []).map((r) => ({
                key: r.id,
                title: r.name ?? "Round",
                meta: date(r.startDate),
                end: <span className="text-muted-foreground">{humanize(r.type)}</span>,
              }))}
            />
          </Panel>
          <Panel title="Tournaments">
            <Items
              empty="No tournaments entered."
              items={(tournamentsQuery.data ?? []).map((t) => ({
                key: t.tournamentId,
                title: t.tournamentName || "Tournament",
                meta: `${humanize(t.registrationRole)} · ${date(t.startDate)}`,
                end: <StatusDot tone={toneFor(t.registrationStatus)}>{humanize(t.registrationStatus)}</StatusDot>,
              }))}
            />
          </Panel>
        </div>
      ) : null}

      {tab === "money" ? (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Panel
            title="Wallet activity"
            description={`Balance ${balance}`}
            actions={
              <>
                {canAccessRoute(myAccess, "/wallet") ? (
                  <Button asChild size="sm" variant="ghost"><Link href={`/wallet?${new URLSearchParams({ account: accountId })}`}>Full ledger</Link></Button>
                ) : null}
                {canManageWallet ? (
                  <>
                    <Button size="sm" variant="outline" onClick={() => setWalletDialog("debit")}>Debit</Button>
                    <Button size="sm" onClick={() => setWalletDialog("credit")}><HandCoins className="size-4" /> Credit</Button>
                  </>
                ) : null}
              </>
            }
          >
            {walletTransactionsQuery.isLoading ? <LoadingState /> : walletTransactionsQuery.isError ? (
              <EmptyState label="Couldn’t load wallet activity." />
            ) : <Items
              empty="No wallet activity yet."
              items={(walletTransactionsQuery.data?.items ?? []).map((tx) => ({
                key: tx.id ?? `${tx.createdAt}`,
                title: humanize(tx.type),
                meta: [formatDateTime(tx.createdAt), tx.notes].filter(Boolean).join(" · "),
                end: <span className="tabular-nums text-foreground">{formatCurrency(tx.amount)}</span>,
              }))}
            />}
          </Panel>
          <Panel title="Payments">
            {paymentsQuery.isLoading ? <LoadingState /> : paymentsQuery.isError ? (
              <EmptyState label="Couldn’t load payments." />
            ) : <Items
              limit={10}
              empty="No payments yet."
              items={(paymentsQuery.data ?? []).map((p) => ({
                key: p.id,
                title: p.paymentType?.name ?? "Payment",
                meta: date(p.createdAt),
                end: (
                  <div className="flex flex-col items-end">
                    <span className="tabular-nums text-foreground">{formatCurrency(p.amount, p.currency)}</span>
                    <StatusDot tone={toneFor(p.status)} className="text-xs text-muted-foreground">
                      {humanize(p.status)}
                    </StatusDot>
                  </div>
                ),
              }))}
            />}
          </Panel>
        </div>
      ) : null}

      {tab === "access" ? (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <ContactPanel accountId={accountId} accountLabel={name} />
          <div className="flex flex-col gap-4">
            <RolePanel accountId={accountId} accountType={profile.accountType} />
            <SessionsPanel accountId={accountId} />
            <DeletionPanel accountId={accountId} accountLabel={name} />
          </div>
        </div>
      ) : null}

      {membershipDialog === "assign" ? (
        <AssignMembershipDialog
          open
          onOpenChange={(open) => !open && setMembershipDialog(null)}
          accountId={accountId}
          accountLabel={name}
          currentPlanId={membership?.plan?.id ?? undefined}
          onAssigned={() => {
            void membershipsQuery.refetch();
            void profileQuery.refetch();
          }}
        />
      ) : null}
      {membershipDialog === "link" ? (
        <LinkMembershipDialog
          open
          onOpenChange={(open) => !open && setMembershipDialog(null)}
          accountId={accountId}
          accountLabel={name}
          existingTybid={tybid}
        />
      ) : null}

      <ComposeEmailDialog
        open={emailOpen}
        onOpenChange={setEmailOpen}
        target={{ kind: "direct", recipients: [{ accountId, email: profile.email, name }] }}
      />

      {walletDialog ? (
        <WalletAdjustmentDialog accountId={accountId} accountName={name} kind={walletDialog} onClose={() => setWalletDialog(null)} />
      ) : null}

      <ResetPasswordDialog
        account={pendingReset ? { id: accountId, label: name, email: profile.email } : null}
        onClose={() => setPendingReset(false)}
      />

      <ConfirmShell
        open={pendingRemoveMembership}
        onOpenChange={setPendingRemoveMembership}
        tone="danger"
        title="Remove membership?"
        description={`${name}'s membership plan and history are removed. The account, Membership ID, wallet and bookings stay, and they pay guest rates from now on.`}
        confirmLabel="Remove"
        busy={removeMembershipMutation.isPending}
        onConfirm={removeMembership}
      />

      <ConfirmShell
        open={pendingDelete}
        onOpenChange={setPendingDelete}
        tone="danger"
        title="Delete account?"
        description={`${name} will lose access. The club keeps any required payment, booking or membership records.`}
        confirmLabel="Delete"
        busy={deleteMutation.isPending}
        onConfirm={deleteAccount}
      />
    </div>
  );
}

const bookingRateLabel = (rate?: { tier: string; price?: number | null } | null) =>
  !rate ? "—" : rate.tier === "override" ? `Special rate · ${formatCurrency(rate.price)}` : rate.tier === "member" ? "Member rate" : "Non-member rate";

export default AccountDetailClient;
