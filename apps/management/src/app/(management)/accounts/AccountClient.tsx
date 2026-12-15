"use client";
import { FilterMenu, PageTitle, SearchBox, SortMenu } from "@/components/ops/page-kit";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";
import Link from "next/link";
import { Link2, Mail, MoreHorizontal, Plus, X } from "lucide-react";

import { AppDataTable, type SortingState } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import { cn } from "@/lib/utils";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { ComposeEmailDialog, type MailRecipient } from "@/components/mail/ComposeEmailDialog";
import { useMe } from "@/hooks/use-me";
import { useListDetailHref } from "@/hooks/use-list-navigation";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useUrlNumber, useUrlSort, useUrlState } from "@/hooks/use-url-state";
import { updateAccount } from "@/api/agents/accounts";
import { formatDateSafe } from "@/lib/dates";
import { Select, SelectItem, SelectValue } from "@/components/ui/select";
import { AppFormDialog } from "@/components/ui/app-dialog";
import {
  OpsInput,
  OpsSelectContent,
  OpsSelectTrigger,
} from "@/components/ops/controls";
import type {
  Account,
  AssignableAccountType,
  CreateAccountRequest,
  UpdateAccountRequest,
} from "@/api/schemas/accounts.schema";
import {
  useAccountProfile,
  useAccounts,
  useCreateAccount,
  useUpdateAccount,
} from "@/hooks/api/use-accounts";
import { AssignMembershipDialog } from "./[accountId]/AssignMembershipDialog";
import { LinkMembershipDialog } from "./LinkMembershipDialog";
import { ResetPasswordDialog, type ResetPasswordTarget } from "./ResetPasswordDialog";
import { useAccountRole, useCanManage, useMyAccess, useRoles, useSetAccountRole } from "@/hooks/use-access";
import { getErrorMessage } from "@/lib/errors";

const FALLBACK_TEXT = "N/A";

function formatDateOrNA(value?: string | null, pattern: string = "MMM d, yyyy") {
  return formatDateSafe(value, pattern, FALLBACK_TEXT);
}

function toSentenceCase(value: string | null | undefined) {
  if (!value) return FALLBACK_TEXT;
  return value
    .split(/[\s_-]+/)
    .filter(Boolean)
    .map((token) => token.charAt(0).toUpperCase() + token.slice(1).toLowerCase())
    .join(" ");
}

type AccountFormState = {
  firstName: string;
  lastName: string;
  username: string;
  email: string;
  phoneNumber: string;
  handicap: string;
  accountType: AssignableAccountType;
};

const INITIAL_FORM_STATE: AccountFormState = {
  firstName: "",
  lastName: "",
  username: "",
  email: "",
  phoneNumber: "",
  handicap: "",
  accountType: "golfer",
};

const ACCOUNT_TYPE_OPTIONS: Array<{ label: string; value: AssignableAccountType }> = [
  { label: "Golfer", value: "golfer" },
  { label: "Starter", value: "starter" },
  { label: "Marshal", value: "marshal" },
  { label: "Staff", value: "staff" },
  { label: "Admin", value: "admin" },
];

function isAssignableAccountType(value: string | null | undefined): value is AssignableAccountType {
  return ACCOUNT_TYPE_OPTIONS.some((option) => option.value === value);
}

function accountToFormState(account: Account): AccountFormState {
  return {
    firstName: account.firstName ?? "",
    lastName: account.lastName ?? "",
    username: account.username ?? "",
    email: account.email ?? "",
    phoneNumber:
      (account as unknown as { phoneNumber?: string | null; phone_number?: string | null })
        .phoneNumber ??
      (account as unknown as { phoneNumber?: string | null; phone_number?: string | null })
        .phone_number ??
      "",
    handicap:
      account.handicap !== undefined && account.handicap !== null
        ? String(account.handicap)
        : "",
    accountType: isAssignableAccountType(account.accountType) ? account.accountType : "golfer",
  };
}

type CreateFormState = {
  firstName: string;
  lastName: string;
  email: string;
  phoneNumber: string;
  accountType: AssignableAccountType;
  /** "" = the built-in role for the account type. */
  roleId: string;
};

const INITIAL_CREATE_FORM_STATE: CreateFormState = {
  firstName: "",
  lastName: "",
  email: "",
  phoneNumber: "",
  accountType: "starter",
  roleId: "",
};

/** Account types whose console access comes from a role. */
const ROLE_ACCOUNT_TYPES: readonly string[] = ["staff", "marshal"];
const BUILT_IN_ROLE = "builtin";


const DEFAULT_SORT: SortingState = [{ id: "created", desc: true }];

export const AccountClient = () => {
  const canManage = useCanManage();
  const router = useRouter();
  const accountHref = useListDetailHref("/accounts");
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 10);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const debouncedSearch = useDebouncedValue(searchTerm.trim());
  const { data: myAccess } = useMyAccess();
  const { data: roles } = useRoles(Boolean(myAccess?.is_admin));
  const setAccountRole = useSetAccountRole();
  // Edit sheet: null = role untouched; BUILT_IN_ROLE = the account type's built-in role.
  const [editRoleId, setEditRoleId] = useState<string | null>(null);
  const [accountTypeFilter, setAccountTypeFilter] = useUrlState("type", "all");
  const [statusFilter, setStatusFilter] = useUrlState("status", "active");
  const [memberFilter, setMemberFilter] = useUrlState("member", "all");
  const [verifiedFilter, setVerifiedFilter] = useUrlState("verified", "all");
  const [loginFilter, setLoginFilter] = useUrlState("login", "all");
  const [sorting, setSorting] = useUrlSort(DEFAULT_SORT);
  const { account: me } = useMe();
  const canManageMembership = useCanManage(["accounts", "memberships"]);
  const canEmail = useCanManage("broadcasts");
  const [emailTo, setEmailTo] = useState<MailRecipient[] | null>(null);
  const [rowDialog, setRowDialog] = useState<{ kind: "assign" | "link"; account: Account } | null>(null);
  const [resetTarget, setResetTarget] = useState<ResetPasswordTarget | null>(null);
  const [selectedAccount, setSelectedAccount] = useState<Account | null>(null);
  const [dialogMode, setDialogMode] = useState<"view" | "edit" | null>(null);
  const editAccountRole = useAccountRole(selectedAccount?.id ?? "", Boolean(myAccess?.is_admin) && dialogMode === "edit");
  const [formState, setFormState] = useState<AccountFormState>(INITIAL_FORM_STATE);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createFormState, setCreateFormState] = useState<CreateFormState>(INITIAL_CREATE_FORM_STATE);

  const sort = sorting[0];
  const changeFilter = (setValue: (value: string) => void) => (value: string) => {
    setValue(value);
    setPage(1);
  };
  const changeSort = (value: SortingState) => {
    setSorting(value);
    setPage(1);
  };

  const yesNo = (value: string) => (value === "yes" || value === "no" ? value : undefined);

  const accountsQuery = useAccounts({
    page,
    pageSize,
    search: debouncedSearch || undefined,
    accountType: accountTypeFilter !== "all" ? accountTypeFilter : undefined,
    isActive: statusFilter === "all" ? "all" : statusFilter === "inactive" ? false : true,
    member: yesNo(memberFilter),
    isVerified: yesNo(verifiedFilter),
    hasLogin: yesNo(loginFilter),
    sortBy: sort ? SORT_KEYS[sort.id] : undefined,
    sortDir: sort ? (sort.desc ? "desc" : "asc") : undefined,
  });

  const accountItems = useMemo(() => accountsQuery.data?.items ?? [], [accountsQuery.data?.items]);

  // Use API results directly - filtering is handled by the API
  const displayedAccounts = accountItems;

  const formMutation = useUpdateAccount();
  const createMutation = useCreateAccount();

  const accountId = dialogMode ? selectedAccount?.id : undefined;
  const profileQuery = useAccountProfile(accountId);

  const editAccount = profileQuery.data ?? selectedAccount;
  const editSourceKey = profileQuery.data ? "profile" : selectedAccount ? "selected" : null;

  // Update form state when editing account
  const prevAccountSnapshot = useRef<string | null>(null);
  // Tracks the account's *actual* type as loaded (which may not be one of the
  // admin-assignable options, e.g. "guest") so we only ever submit accountType
  // when the admin explicitly changes it — never as a silent side effect of
  // the dropdown defaulting to "golfer" for an unrecognized type.
  const originalAccountTypeRef = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (dialogMode === "edit" && editAccount) {
      const snapshotKey = `${editSourceKey}:${editAccount.id}:${editAccount.updatedAt ?? ""}`;
      if (prevAccountSnapshot.current === snapshotKey) {
        return;
      }
      prevAccountSnapshot.current = snapshotKey;
      originalAccountTypeRef.current = editAccount.accountType;
      setFormState(accountToFormState(editAccount));
    }
  }, [dialogMode, editAccount, editSourceKey]);

  const handleViewAccount = (account: Account) => {
    router.push(accountHref(`/accounts/${encodeURIComponent(account.id)}`));
  };

  const handleEditAccount = (account: Account) => {
    setSelectedAccount(account);
    setDialogMode("edit");
  };

  const handleCloseDialog = () => {
    setDialogMode(null);
    setSelectedAccount(null);
    setEditRoleId(null);
    setFormState(INITIAL_FORM_STATE);
    prevAccountSnapshot.current = null;
    originalAccountTypeRef.current = undefined;
  };

  const handleFormChange =
    (field: keyof Omit<AccountFormState, "accountType">) =>
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const value = event.target.value;
      setFormState((previous) => ({
        ...previous,
        [field]: value,
      }));
    };

  const handleAccountTypeChange = (value: string) => {
    if (!isAssignableAccountType(value)) return;
    setFormState((previous) => ({ ...previous, accountType: value }));
  };

  const handleSubmit = () => {
    if (!selectedAccount) return;
    const payload: UpdateAccountRequest = {
      firstName: formState.firstName || undefined,
      lastName: formState.lastName || undefined,
      username: formState.username || undefined,
      email: formState.email || undefined,
      phoneNumber: formState.phoneNumber || undefined,
      handicap:
        formState.handicap.trim().length > 0
          ? formState.handicap.trim()
          : undefined,
      // Only include accountType if the admin actually changed it — the
      // dropdown falls back to "golfer" for account types outside the
      // admin-assignable set (e.g. "guest"), so submitting unconditionally
      // could silently overwrite an account's real type.
      accountType:
        formState.accountType !== originalAccountTypeRef.current
          ? formState.accountType
          : undefined,
    };

    formMutation.mutate(
      { accountId: selectedAccount.id, payload },
      {
        onSuccess: async (response) => {
          const savedRole = editAccountRole.data?.role_id ?? BUILT_IN_ROLE;
          if (editRoleId !== null && editRoleId !== savedRole) {
            try {
              await setAccountRole.mutateAsync({
                accountId: selectedAccount.id,
                roleId: editRoleId === BUILT_IN_ROLE ? null : editRoleId,
              });
            } catch (error) {
              toast.error(getErrorMessage(error, "Account saved, but the role couldn't be changed"));
            }
          }
          if (response.setPasswordEmailSent === true) {
            toast.success("Account updated. They've been emailed a link to set their password.");
          } else if (response.setPasswordEmailSent === false) {
            toast.error("Account updated, but the set-password email couldn't be sent.");
          } else {
            toast.success("Account updated");
          }
          if (response.data) {
            setSelectedAccount((prev) =>
              prev ? { ...prev, ...response.data } : prev,
            );
          }
          handleCloseDialog();
        },
        onError: (error: unknown) => {
          const message =
            getErrorMessage(error, "Unable to update account");
          toast.error(message);
        },
      },
    );
  };

  const handleCreateFormChange =
    (field: keyof Omit<CreateFormState, "accountType">) =>
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const value = event.target.value;
      setCreateFormState((previous) => ({
        ...previous,
        [field]: value,
      }));
    };

  const handleCreateAccountTypeChange = (value: string) => {
    if (!isAssignableAccountType(value)) return;
    setCreateFormState((previous) => ({ ...previous, accountType: value }));
  };

  const handleCloseCreateDialog = () => {
    setIsCreateOpen(false);
    setCreateFormState(INITIAL_CREATE_FORM_STATE);
  };

  const handleCreateSubmit = () => {
    if (!createFormState.firstName.trim() || !createFormState.lastName.trim()) {
      toast.error("First name and last name are required");
      return;
    }
    const email = createFormState.email.trim();
    if (!email) {
      // Email is required (not just optional metadata) here because it's how
      // the new user receives their password-setup link — there is no other
      // credential-delivery mechanism for admin-created accounts.
      toast.error("Email is required so the new user can set their password");
      return;
    }
    const payload: CreateAccountRequest = {
      firstName: createFormState.firstName.trim(),
      lastName: createFormState.lastName.trim(),
      email,
      phoneNumber: createFormState.phoneNumber.trim() || undefined,
      accountType: createFormState.accountType,
      roleId:
        ROLE_ACCOUNT_TYPES.includes(createFormState.accountType) && createFormState.roleId
          ? createFormState.roleId
          : undefined,
    };

    createMutation.mutate(payload, {
      onSuccess: async (response) => {
        handleCloseCreateDialog();
        const username = response.data?.account?.username;
        toast.success("Account created", {
          description: `A password-setup email was sent to ${email}${username ? ` · @${username}` : ""}.`,
        });
      },
      onError: (error: unknown) => {
        const message =
          getErrorMessage(error, "Unable to create account");
        toast.error(message);
      },
    });
  };

  const accountLabelOf = (account: Account) =>
    [account.firstName, account.lastName].filter(Boolean).join(" ") || account.email || account.username || "this account";

  const columns = useMemo<ColumnDef<Account>[]>(
    () =>
      [
        {
          id: "profile",
          header: "Name",
          accessorFn: (account) => [account.firstName, account.lastName].filter(Boolean).join(" "),
          cell: ({ row }) => <NameCell account={row.original} href={accountHref(`/accounts/${encodeURIComponent(row.original.id)}`)} />,
        },
        {
          id: "membership",
          header: "Membership",
          accessorFn: (account) => account.membershipNumber ?? "",
          cell: ({ row }) => <MembershipCell account={row.original} />,
        },
        {
          id: "type",
          header: "Type",
          accessorFn: (account) => account.accountType ?? "",
          cell: ({ row }) => (
            <span className="inline-flex rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80">
              {toSentenceCase(row.original.accountType)}
            </span>
          ),
        },
        {
          id: "status",
          header: "Status",
          enableSorting: false,
          cell: ({ row }) => <ActiveCell account={row.original} />,
        },
        {
          accessorKey: "handicap",
          header: "HCP",
          meta: { align: "right" },
          cell: ({ row }) => (
            <span className="text-sm tabular-nums text-foreground">
              {row.original.handicap != null ? Number(row.original.handicap).toFixed(1) : "—"}
            </span>
          ),
        },
        {
          id: "created",
          header: "Joined",
          accessorFn: (account) => account.createdAt ?? "",
          cell: ({ row }) => <DateCell value={row.original.createdAt} />,
        },
        {
          id: "updated",
          header: "Updated",
          accessorFn: (account) => account.updatedAt ?? "",
          cell: ({ row }) => <DateCell value={row.original.updatedAt} />,
        },
        {
          id: "actions",
          header: "",
          enableSorting: false,
          cell: ({ row }) => {
            const account = row.original;
            return (
              <div className="flex justify-end" onClick={(e) => e.stopPropagation()}>
                <AppDropdown>
                  <AppDropdownTrigger asChild>
                    <button
                      type="button"
                      aria-label={`Actions for ${accountLabelOf(account)}`}
                      className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                      <MoreHorizontal className="size-4" />
                    </button>
                  </AppDropdownTrigger>
                  <AppDropdownContent align="end" className="w-52">
                    <AppDropdownItem onSelect={() => handleViewAccount(account)}>View details</AppDropdownItem>
                    {canManage ? (
                      <AppDropdownItem onSelect={() => handleEditAccount(account)}>Edit details</AppDropdownItem>
                    ) : null}
                    {canEmail && account.email ? (
                      <AppDropdownItem onSelect={() => setEmailTo([{ accountId: account.id, email: account.email, name: accountLabelOf(account) }])}>
                        Send email
                      </AppDropdownItem>
                    ) : null}
                    {canManage && account.id !== me?.id && (myAccess?.is_admin || !["admin", "staff", "dev"].includes(account.accountType ?? "")) ? (
                      <AppDropdownItem
                        onSelect={() => setResetTarget({ id: account.id, label: accountLabelOf(account), email: account.email })}
                      >
                        Reset password
                      </AppDropdownItem>
                    ) : null}
                    {canManageMembership ? (
                      <>
                        <AppDropdownSeparator />
                        {!account.isMember ? (
                          <AppDropdownItem onSelect={() => setRowDialog({ kind: "link", account })}>
                            Link club membership
                          </AppDropdownItem>
                        ) : null}
                        <AppDropdownItem onSelect={() => setRowDialog({ kind: "assign", account })}>
                          {account.isMember ? "Change plan" : "New membership plan"}
                        </AppDropdownItem>
                      </>
                    ) : null}
                  </AppDropdownContent>
                </AppDropdown>
              </div>
            );
          },
        },
      ] satisfies ColumnDef<Account>[],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [accountHref, canManage, canManageMembership, canEmail, me?.id, myAccess?.is_admin],
  );

  const isEditOpen = dialogMode === "edit" && Boolean(selectedAccount);
  const editShowsRole = Boolean(myAccess?.is_admin) && ["staff", "dev", "marshal"].includes(formState.accountType);

  const filtersActive =
    accountTypeFilter !== "all" || statusFilter !== "active" || memberFilter !== "all" || verifiedFilter !== "all" || loginFilter !== "all";
  const resetFilters = () => {
    setSearchTerm("");
    setAccountTypeFilter("all");
    setPage(1);
    setStatusFilter("active");
    setMemberFilter("all");
    setVerifiedFilter("all");
    setLoginFilter("all");
  };
  const total = accountsQuery.data?.total ?? 0;
  const currentSort = SORT_OPTIONS.find((o) => o.id === sort?.id && o.desc === sort?.desc);

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Accounts"
        subtitle={
          accountsQuery.isLoading || accountsQuery.isError
            ? "Golfers, guests and staff."
            : `${total.toLocaleString()} ${total === 1 ? "account" : "accounts"}${filtersActive || accountTypeFilter !== "all" || debouncedSearch ? " match" : ""}`
        }
        actions={
          <>
            <Button variant="outline" asChild>
              <Link href="/accounts/membership-links">
                <Link2 className="size-4" /> Membership links
              </Link>
            </Button>
            {canManage ? (
              <Button onClick={() => setIsCreateOpen(true)}>
                <Plus className="size-4" /> New account
              </Button>
            ) : null}
          </>
        }
      />

      <AppDataTable<Account>
        data={displayedAccounts}
        columns={columns}
        isLoading={accountsQuery.isLoading || accountsQuery.isFetching}
        initialSorting={sorting}
        onSortingChange={changeSort}
        toolbar={
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <SearchBox value={searchTerm} onChange={changeFilter(setSearchTerm)} placeholder="Search name, email, phone or ID" />
              <FilterMenu label="Account type" options={TYPE_OPTIONS} value={accountTypeFilter} onChange={changeFilter(setAccountTypeFilter)} />
              <FilterMenu label="Status" value={statusFilter} defaultValue="active" onChange={changeFilter(setStatusFilter)} options={STATUS_FILTER} />
              <FilterMenu label="Membership" value={memberFilter} defaultValue="all" onChange={changeFilter(setMemberFilter)} options={MEMBER_FILTER} />
              <FilterMenu label="Email" value={verifiedFilter} defaultValue="all" onChange={changeFilter(setVerifiedFilter)} options={VERIFIED_FILTER} />
              <FilterMenu label="Sign-in" value={loginFilter} defaultValue="all" onChange={changeFilter(setLoginFilter)} options={LOGIN_FILTER} />
              {filtersActive ? (
                <button
                  type="button"
                  onClick={resetFilters}
                  className="inline-flex h-9 items-center gap-1 px-2 text-sm text-muted-foreground hover:text-foreground"
                >
                  <X className="size-3.5" /> Reset
                </button>
              ) : null}
              <div className="ml-auto">
                <SortMenu
                  value={currentSort?.key ?? ""}
                  onChange={(key) => {
                    const option = SORT_OPTIONS.find((o) => o.key === key);
                    if (option) changeSort([{ id: option.id, desc: option.desc }]);
                  }}
                  options={SORT_OPTIONS.map((o) => ({ label: o.label, value: o.key }))}
                />
              </div>
            </div>
          </div>
        }
        selection={{
          getRowId: (account) => account.id,
          // Not your own account: you can't deactivate yourself.
          isRowSelectable: (account) => account.id !== me?.id,
          exportName: "accounts",
          exportRow: (account) => ({
            Name: [account.firstName, account.lastName].filter(Boolean).join(" "),
            Email: account.email ?? "",
            Phone: account.phoneNumber ?? "",
            Type: account.accountType ?? "",
            "Membership ID": account.membershipNumber ?? "",
            Member: account.isMember ? "yes" : "no",
            Active: account.isActive === false ? "no" : "yes",
            Verified: account.isVerified ? "yes" : "no",
            Joined: account.createdAt ?? "",
            Updated: account.updatedAt ?? "",
          }),
          actions:
            canManage || canEmail
              ? (rows, clear) => (
                <>
                  {canEmail ? (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setEmailTo(rows.map((a) => ({ accountId: a.id, email: a.email, name: accountLabelOf(a) })))
                      }
                    >
                      <Mail className="size-4" /> Email ({rows.length})
                    </Button>
                  ) : null}
                  {canManage ? (
                  <>
                  <BulkActionButton
                    rows={rows}
                    label="Activate"
                    done="activated"
                    rowLabel={accountLabelOf}
                    run={(a) => updateAccount(a.id, { isActive: true })}
                    onDone={() => {
                      clear();
                      void accountsQuery.refetch();
                    }}
                  />
                  <BulkActionButton
                    rows={rows}
                    label="Deactivate"
                    done="deactivated"
                    rowLabel={accountLabelOf}
                    run={(a) => updateAccount(a.id, { isActive: false })}
                    onDone={() => {
                      clear();
                      void accountsQuery.refetch();
                    }}
                  />
                  </>
                  ) : null}
                </>
              )
              : undefined,
        }}
        onRowClick={handleViewAccount}
        pagination={accountsQuery.data ? {
          page: accountsQuery.data.page,
          pageSize: accountsQuery.data.pageSize,
          total,
          label: "Accounts",
          onPageChange: setPage,
          onPageSizeChange: (next) => {
            setPageSize(next);
            setPage(1);
          },
          showPageSizeControl: true,
        } : undefined}
        emptyState={accountsQuery.isError ? {
          title: "Couldn’t load accounts",
          description: "Try loading the list again.",
          action: <Button variant="outline" size="sm" onClick={() => void accountsQuery.refetch()}>Try again</Button>,
        } : {
          title: "No accounts found",
          description: filtersActive || debouncedSearch ? "Try a different search, or reset the filters." : "Accounts appear here once people sign up.",
          action:
            filtersActive || debouncedSearch ? (
              <Button variant="outline" size="sm" onClick={resetFilters}>
                Reset filters
              </Button>
            ) : undefined,
        }}
      />

      {rowDialog?.kind === "assign" ? (
        <AssignMembershipDialog
          open
          onOpenChange={(open) => !open && setRowDialog(null)}
          accountId={rowDialog.account.id}
          accountLabel={accountLabelOf(rowDialog.account)}
          currentPlanId={rowDialog.account.membership?.plan?.id ?? undefined}
          onAssigned={() => void accountsQuery.refetch()}
        />
      ) : null}
      {rowDialog?.kind === "link" ? (
        <LinkMembershipDialog
          open
          onOpenChange={(open) => !open && setRowDialog(null)}
          accountId={rowDialog.account.id}
          accountLabel={accountLabelOf(rowDialog.account)}
          existingTybid={(rowDialog.account as unknown as { tybid?: string | null }).tybid}
        />
      ) : null}

      <ResetPasswordDialog account={resetTarget} onClose={() => setResetTarget(null)} />

      {emailTo ? (
        <ComposeEmailDialog
          open
          onOpenChange={(open) => !open && setEmailTo(null)}
          target={{ kind: "direct", recipients: emailTo }}
          onSent={() => setEmailTo(null)}
        />
      ) : null}

      {/* Edit account */}
      <AppFormDialog
        as="sheet"
        size="lg"
        open={isEditOpen}
        onOpenChange={(open) => {
          if (!open) handleCloseDialog();
        }}
        title="Update account"
        onSubmit={handleSubmit}
        submitLabel={formMutation.isPending || setAccountRole.isPending ? "Saving…" : "Save changes"}
        isSubmitting={formMutation.isPending || setAccountRole.isPending}
      >
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name">
              <OpsInput value={formState.firstName} onChange={handleFormChange("firstName")} placeholder="Admin" />
            </Field>
            <Field label="Last name">
              <OpsInput value={formState.lastName} onChange={handleFormChange("lastName")} placeholder="User" />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Username">
              <OpsInput value={formState.username} onChange={handleFormChange("username")} placeholder="superadmin" />
            </Field>
            <Field label="Email">
              <OpsInput
                type="email"
                value={formState.email}
                onChange={handleFormChange("email")}
                placeholder="admin@golfapp.com"
              />
            </Field>
          </div>
          <Field label="Phone number">
            <OpsInput
              value={formState.phoneNumber}
              onChange={handleFormChange("phoneNumber")}
              placeholder="+234 800 000 0000"
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Handicap">
              <OpsInput value={formState.handicap} onChange={handleFormChange("handicap")} placeholder="10.5" />
            </Field>
            <SelectField
              label="Account type"
              value={formState.accountType}
              onChange={handleAccountTypeChange}
              options={ACCOUNT_TYPE_OPTIONS}
            />
            {editShowsRole ? (
              <SelectField
                label="Role"
                value={editRoleId ?? editAccountRole.data?.role_id ?? BUILT_IN_ROLE}
                onChange={setEditRoleId}
                options={[
                  { label: "Built-in for this account type", value: BUILT_IN_ROLE },
                  ...(roles ?? []).filter((r) => !r.is_system).map((r) => ({ label: r.name, value: r.id })),
                ]}
              />
            ) : null}
          </div>
        </div>
      </AppFormDialog>

      {/* Create account */}
      <AppFormDialog
        as="sheet"
        size="lg"
        open={isCreateOpen}
        onOpenChange={(open) => {
          if (!open) handleCloseCreateDialog();
        }}
        title="Create account"
        description="The new user receives an email to set their password."
        onSubmit={handleCreateSubmit}
        submitLabel={createMutation.isPending ? "Creating…" : "Create account"}
        isSubmitting={createMutation.isPending}
      >
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name">
              <OpsInput
                required
                value={createFormState.firstName}
                onChange={handleCreateFormChange("firstName")}
                placeholder="Ada"
              />
            </Field>
            <Field label="Last name">
              <OpsInput
                required
                value={createFormState.lastName}
                onChange={handleCreateFormChange("lastName")}
                placeholder="Lovelace"
              />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Email">
              <OpsInput
                type="email"
                required
                value={createFormState.email}
                onChange={handleCreateFormChange("email")}
                placeholder="starter@golfapp.com"
              />
            </Field>
            <Field label="Phone number">
              <OpsInput
                value={createFormState.phoneNumber}
                onChange={handleCreateFormChange("phoneNumber")}
                placeholder="+234 800 000 0000"
              />
            </Field>
          </div>
          <SelectField
            label="Account type"
            value={createFormState.accountType}
            onChange={handleCreateAccountTypeChange}
            options={ACCOUNT_TYPE_OPTIONS}
          />
          {myAccess?.is_admin && ROLE_ACCOUNT_TYPES.includes(createFormState.accountType) ? (
            <SelectField
              label="Role"
              value={createFormState.roleId || BUILT_IN_ROLE}
              onChange={(value) =>
                setCreateFormState((previous) => ({ ...previous, roleId: value === BUILT_IN_ROLE ? "" : value }))
              }
              options={[
                { label: "Built-in for this account type", value: BUILT_IN_ROLE },
                ...(roles ?? []).filter((r) => !r.is_system).map((r) => ({ label: r.name, value: r.id })),
              ]}
            />
          ) : null}
        </div>
      </AppFormDialog>
    </div>
  );
};

type FilterOption = { label: string; value: string };

const TYPE_OPTIONS: FilterOption[] = [
  { label: "All", value: "all" },
  { label: "Golfers", value: "golfer" },
  { label: "Guests", value: "guest" },
  { label: "Staff", value: "staff" },
  { label: "Marshals", value: "marshal" },
  { label: "Starters", value: "starter" },
  { label: "Admins", value: "admin" },
];
const STATUS_FILTER: FilterOption[] = [
  { label: "Active", value: "active" },
  { label: "Deactivated", value: "inactive" },
  { label: "Any", value: "all" },
];
const MEMBER_FILTER: FilterOption[] = [
  { label: "Any", value: "all" },
  { label: "Members", value: "yes" },
  { label: "Not members", value: "no" },
];
const VERIFIED_FILTER: FilterOption[] = [
  { label: "Any", value: "all" },
  { label: "Verified", value: "yes" },
  { label: "Not verified", value: "no" },
];
const LOGIN_FILTER: FilterOption[] = [
  { label: "Any", value: "all" },
  { label: "Has a password", value: "yes" },
  { label: "Never activated", value: "no" },
];

/** Table column -> the API's sort key (server-side, so it covers every page). */
const SORT_KEYS: Record<string, "created_at" | "updated_at" | "name" | "account_type" | "handicap" | "membership_number"> = {
  profile: "name",
  type: "account_type",
  handicap: "handicap",
  membership: "membership_number",
  created: "created_at",
  updated: "updated_at",
};

const SORT_OPTIONS = [
  { key: "newest", label: "Newest", id: "created", desc: true },
  { key: "oldest", label: "Oldest", id: "created", desc: false },
  { key: "updated", label: "Recently updated", id: "updated", desc: true },
  { key: "name-asc", label: "Name A–Z", id: "profile", desc: false },
  { key: "name-desc", label: "Name Z–A", id: "profile", desc: true },
  { key: "hcp-asc", label: "Lowest handicap", id: "handicap", desc: false },
] as const;

function initialsOf(account: Account): string {
  const letters = [account.firstName, account.lastName].map((n) => (n ?? "").trim().charAt(0)).join("");
  return (letters || (account.email ?? "?").charAt(0)).toUpperCase();
}

function NameCell({ account, href }: { account: Account; href: string }) {
  const name = [account.title, account.firstName, account.lastName].filter(Boolean).join(" ") || account.username || "No name";
  const image = account.profileImageUrl;
  return (
    <div className="flex min-w-0 items-center gap-3">
      {image ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={image} alt="" className="size-9 shrink-0 rounded-full object-cover" />
      ) : (
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
          {initialsOf(account)}
        </span>
      )}
      <div className="min-w-0">
        <Link href={href} onClick={(event) => event.stopPropagation()} className="block truncate text-sm font-semibold text-foreground no-underline hover:text-primary focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">{name}</Link>
        <p className="truncate text-xs text-muted-foreground">
          {account.email ?? account.phoneNumber ?? "No email"}
          {account.email && account.isVerified === false ? " · unverified" : ""}
        </p>
      </div>
    </div>
  );
}

const MEMBERSHIP_DOT: Record<string, string> = {
  active: "bg-emerald-500",
  paid: "bg-emerald-500",
  new: "bg-amber-500",
  pending: "bg-amber-500",
  unpaid: "bg-red-500",
  expired: "bg-red-500",
  cancelled: "bg-muted-foreground",
};

function MembershipCell({ account }: { account: Account }) {
  if (!account.isMember) {
    // A past membership that has run out: say so, rather than "Not a member" beside a plan.
    const lastYear = account.membership?.endDate?.slice(0, 4);
    return (
      <span className="text-sm text-muted-foreground">
        {lastYear ? `Lapsed · last ${lastYear}` : "Not a member"}
      </span>
    );
  }
  const status = (account.membership?.status ?? "active").toLowerCase();
  return (
    <div className="min-w-0">
      <p className="font-mono text-sm text-foreground">{account.membershipNumber ?? "—"}</p>
      <p className="flex items-center gap-1.5 truncate text-xs text-muted-foreground">
        <span className={cn("size-1.5 shrink-0 rounded-full", MEMBERSHIP_DOT[status] ?? "bg-muted-foreground")} />
        {[toSentenceCase(status), account.membership?.plan?.planName].filter(Boolean).join(" · ")}
      </p>
    </div>
  );
}

function ActiveCell({ account }: { account: Account }) {
  const active = account.isActive !== false;
  return (
    <span className="inline-flex items-center gap-1.5 text-sm text-foreground">
      <span className={cn("size-2 rounded-full", active ? "bg-emerald-500" : "bg-muted-foreground/50")} />
      {active ? "Active" : "Deactivated"}
    </span>
  );
}

function DateCell({ value }: { value?: string | null }) {
  if (!value) return <span className="text-sm text-muted-foreground">—</span>;
  return (
    <span className="whitespace-nowrap text-sm text-muted-foreground" title={formatDateOrNA(value, "PPP p")}>
      {formatDateOrNA(value, "d MMM yyyy")}
    </span>
  );
}

type FieldProps = {
  label: string;
  children: React.ReactNode;
};

function Field({ label, children }: FieldProps) {
  return (
    <label className="grid gap-1.5 text-sm font-medium">
      {label}
      {children}
    </label>
  );
}

type SelectFieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ label: string; value: string }>;
};

function SelectField({ label, value, onChange, options }: SelectFieldProps) {
  return (
    <Field label={label}>
      <Select value={value} onValueChange={onChange}>
        <OpsSelectTrigger className="w-full text-sm">
          <SelectValue />
        </OpsSelectTrigger>
        <OpsSelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </OpsSelectContent>
      </Select>
    </Field>
  );
}
