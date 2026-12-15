"use client";

import { PageTitle, RowMenu, TabNav } from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { useCallback, useMemo, useState, type ReactNode } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";

import { AppDataTable } from "@/components/ui/app-table";
import { formatDateSafe } from "@/lib/dates";
import { formatCurrencySafe } from "@/lib/currency";
import { AppDetailDialog, AppDialogActionButton, AppFormDialog } from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type {
  PaymentAccount,
  PaymentSplitRule,
  PaymentType,
} from "@/api/schemas/payment.schema";
import {
  useCreatePaymentAccount,
  useCreatePaymentSplitRule,
  useCreatePaymentType,
  useDeletePaymentAccount,
  useDeletePaymentSplitRule,
  usePaymentAccount,
  usePaymentAccountSummary,
  usePaymentAccounts,
  usePaymentBanks,
  usePaymentSplitRules,
  usePaymentTypes,
  useSyncPaymentAccount,
} from "@/hooks/api/use-payments";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { InfoGrid } from "@/app/(management)/memberships/components/InfoGrid";
import { useCanManage } from "@/hooks/use-access";

const BANK_DATALIST_ID = "management-payment-bank-codes";

const INITIAL_PAYMENT_TYPE_FORM = {
  name: "",
  code: "",
  description: "",
  isActive: true,
};

const INITIAL_PAYMENT_ACCOUNT_FORM = {
  accountName: "",
  accountNumber: "",
  accountHolderName: "",
  bankCode: "",
  bankName: "",
  description: "",
  isActive: true,
};

type SplitAllocationForm = { accountId: string; percentage: string; isPrimary: boolean };

const INITIAL_SPLIT_FORM = {
  paymentTypeId: "",
  allocations: [{ accountId: "", percentage: "100", isPrimary: true }] as SplitAllocationForm[],
};

const SECTION_OPTIONS = [
  { id: "types", label: "Payment types" },
  { id: "accounts", label: "Accounts" },
  { id: "splits", label: "Split rules" },
] as const;

type SectionId = typeof SECTION_OPTIONS[number]["id"];

export const PaymentInfrastructureClient = () => {
  const canManage = useCanManage("payment_setup");
  const [activeSection, setActiveSection] = useState<SectionId>("types");
  const paymentTypesQuery = usePaymentTypes();
  const paymentAccountsQuery = usePaymentAccounts();
  const paymentSplitRulesQuery = usePaymentSplitRules();
  const paymentBanksQuery = usePaymentBanks();

  const createPaymentTypeMutation = useCreatePaymentType();
  const createPaymentAccountMutation = useCreatePaymentAccount();
  const createSplitRuleMutation = useCreatePaymentSplitRule();
  const syncPaymentAccountMutation = useSyncPaymentAccount();
  const deletePaymentAccountMutation = useDeletePaymentAccount();
  const deletePaymentSplitRuleMutation = useDeletePaymentSplitRule();

  const [typeDialogOpen, setTypeDialogOpen] = useState(false);
  const [accountDialogOpen, setAccountDialogOpen] = useState(false);
  const [splitDialogOpen, setSplitDialogOpen] = useState(false);
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
  const [deleteAccountDialogOpen, setDeleteAccountDialogOpen] = useState(false);
  const [deleteSplitRuleDialogOpen, setDeleteSplitRuleDialogOpen] = useState(false);
  const [accountIdPendingDelete, setAccountIdPendingDelete] = useState<string | null>(null);
  const [splitRuleIdPendingDelete, setSplitRuleIdPendingDelete] = useState<string | null>(null);
  
  const selectedAccountQuery = usePaymentAccount(selectedAccountId ?? undefined);
  const selectedAccountSummaryQuery = usePaymentAccountSummary(selectedAccountId ?? undefined);

  const paymentTypes = useMemo(() => paymentTypesQuery.data ?? [], [paymentTypesQuery.data]);
  const paymentAccounts = useMemo(() => paymentAccountsQuery.data ?? [], [paymentAccountsQuery.data]);
  const paymentSplitRules = paymentSplitRulesQuery.data ?? [];
  const paymentBanks = paymentBanksQuery.data ?? [];

  const paymentTypeMap = useMemo(() => {
    return new Map(paymentTypes.map((type) => [type.id, type]));
  }, [paymentTypes]);

  const paymentAccountMap = useMemo(() => {
    return new Map(paymentAccounts.map((account) => [account.id, account]));
  }, [paymentAccounts]);

  const [paymentTypeForm, setPaymentTypeForm] = useState(INITIAL_PAYMENT_TYPE_FORM);
  const [paymentAccountForm, setPaymentAccountForm] = useState(INITIAL_PAYMENT_ACCOUNT_FORM);
  const [splitRuleForm, setSplitRuleForm] = useState(INITIAL_SPLIT_FORM);

  const openDeletePaymentAccountDialog = useCallback((accountId: string) => {
    setAccountIdPendingDelete(accountId);
    setDeleteAccountDialogOpen(true);
  }, []);

  const openDeletePaymentSplitRuleDialog = useCallback((ruleId: string) => {
    setSplitRuleIdPendingDelete(ruleId);
    setDeleteSplitRuleDialogOpen(true);
  }, []);

  const submitDeletePaymentAccount = useCallback(() => {
    if (!accountIdPendingDelete) return;
    deletePaymentAccountMutation.mutate(
      { accountId: accountIdPendingDelete, force: false },
      {
        onSuccess: () => {
          toast.success("Payment account deleted");
          if (selectedAccountId === accountIdPendingDelete) {
            setSelectedAccountId(null);
          }
          setDeleteAccountDialogOpen(false);
          setAccountIdPendingDelete(null);
        },
      },
    );
  }, [accountIdPendingDelete, deletePaymentAccountMutation, selectedAccountId]);

  const submitDeletePaymentSplitRule = useCallback(() => {
    if (!splitRuleIdPendingDelete) return;
    deletePaymentSplitRuleMutation.mutate(splitRuleIdPendingDelete, {
      onSuccess: () => {
        toast.success("Split rule deleted");
        setDeleteSplitRuleDialogOpen(false);
        setSplitRuleIdPendingDelete(null);
      },
    });
  }, [deletePaymentSplitRuleMutation, splitRuleIdPendingDelete]);

  const paymentTypeColumns = useMemo<ColumnDef<PaymentType>[]>(() => {
    return [
      {
        accessorKey: "name",
        header: "Name",
        cell: ({ row }) => (
          <div className="flex flex-col text-sm text-foreground">
            <span className="font-semibold">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.code}</span>
          </div>
        ),
      },
      {
        accessorKey: "description",
        header: "Description",
        cell: ({ row }) => (
          <span className="text-sm text-foreground/90">
            {row.original.description ?? "—"}
          </span>
        ),
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <StatusPill active={(row.original.isActive ?? true) === true} />
        ),
      },
      {
        id: "createdAt",
        header: "Created",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatDate(row.original.createdAt)}
          </span>
        ),
      },
    ];
  }, []);

  const paymentAccountColumns = useMemo<ColumnDef<PaymentAccount>[]>(() => {
    return [
      {
        accessorKey: "accountName",
        header: "Account",
        cell: ({ row }) => (
          <div className="flex flex-col text-sm text-foreground">
            <span className="font-semibold">{row.original.accountName}</span>
            <span className="text-xs text-muted-foreground">
              {row.original.accountNumber}
            </span>
          </div>
        ),
      },
      {
        id: "bank",
        header: "Bank",
        cell: ({ row }) => (
          <div className="text-sm text-foreground">
            {row.original.bankName ?? "Unknown bank"}
            {row.original.bankCode ? (
              <span className="text-xs text-muted-foreground"> • {row.original.bankCode}</span>
            ) : null}
          </div>
        ),
      },
      {
        id: "holder",
        header: "Holder",
        cell: ({ row }) => (
          <div className="text-sm text-foreground/90">
            {row.original.accountHolderName ?? "—"}
            {row.original.description ? (
              <p className="text-xs text-muted-foreground">{row.original.description}</p>
            ) : null}
          </div>
        ),
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <StatusPill active={(row.original.isActive ?? true) === true} />
        ),
      },
      {
        id: "createdAt",
        header: "Created",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatDate(row.original.createdAt)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <RowMenu
            actions={[
              { label: "View", onSelect: () => setSelectedAccountId(row.original.id) },
              {
                label: "Delete",
                destructive: true,
                separated: true,
                hidden: !canManage,
                onSelect: () => openDeletePaymentAccountDialog(row.original.id),
              },
            ]}
          />
        ),
      },
    ];
  }, [canManage, openDeletePaymentAccountDialog]);

  const splitRuleColumns = useMemo<ColumnDef<PaymentSplitRule>[]>(() => {
    return [
      {
        id: "type",
        header: "Payment type",
        cell: ({ row }) => {
          const type = paymentTypeMap.get(row.original.paymentTypeId ?? "");
          return (
            <div className="flex flex-col text-sm text-foreground">
              <span className="font-semibold">{type?.name ?? "—"}</span>
              {type?.code ? (
                <span className="text-xs text-muted-foreground">{type.code}</span>
              ) : null}
              <span className="font-mono text-xs text-muted-foreground">
                {row.original.paystackSplitCode ?? "No Paystack split"}
              </span>
            </div>
          );
        },
      },
      {
        id: "allocations",
        header: "Allocations",
        cell: ({ row }) => {
          const allocations = row.original.allocations ?? [];
          if (!allocations.length) {
            return <span className="text-sm text-foreground/70">—</span>;
          }
          return (
            <div className="flex flex-col gap-1">
              {allocations.map((allocation) => {
                const account = allocation.paymentAccountId
                  ? paymentAccountMap.get(allocation.paymentAccountId)
                  : undefined;
                return (
                  <div
                    key={allocation.id ?? `${allocation.paymentAccountId}-${allocation.splitPercentage}`}
                    className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs text-foreground"
                  >
                    <span className="font-semibold">
                      {allocation.splitPercentage ?? 0}%
                    </span>
                    <span className="text-muted-foreground">
                      {account?.accountName ?? "Payment account"}
                    </span>
                    {allocation.isPrimary ? (
                      <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold text-primary">
                        Primary
                      </span>
                    ) : null}
                  </div>
                );
              })}
            </div>
          );
        },
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <StatusPill active={(row.original.isActive ?? true) === true} />
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <RowMenu
            actions={[
              {
                label: "Delete",
                destructive: true,
                hidden: !canManage,
                onSelect: () => openDeletePaymentSplitRuleDialog(row.original.id),
              },
            ]}
          />
        ),
      },
    ];
  }, [
    canManage,
    openDeletePaymentSplitRuleDialog,
    paymentAccountMap,
    paymentTypeMap,
  ]);

  const handlePaymentTypeSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!paymentTypeForm.name.trim() || !paymentTypeForm.code.trim()) {
      toast.error("Payment type name and code are required");
      return;
    }

    createPaymentTypeMutation.mutate(
      {
        name: paymentTypeForm.name.trim(),
        code: paymentTypeForm.code.trim(),
        description: paymentTypeForm.description.trim() || undefined,
        isActive: paymentTypeForm.isActive,
      },
      {
        onSuccess: () => {
          toast.success("Payment type created");
          setPaymentTypeForm(INITIAL_PAYMENT_TYPE_FORM);
          setTypeDialogOpen(false);
        },
        onError: (error) => {
          toast.error(getErrorMessage(error, "Unable to create payment type"));
        },
      },
    );
  };

  const handlePaymentAccountSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!paymentAccountForm.accountName.trim() || !paymentAccountForm.accountNumber.trim()) {
      toast.error("Account name and number are required");
      return;
    }

    const matchedBank = paymentBanks.find((bank) => bank.code === paymentAccountForm.bankCode);

    createPaymentAccountMutation.mutate(
      {
        accountName: paymentAccountForm.accountName.trim(),
        accountNumber: paymentAccountForm.accountNumber.trim(),
        accountHolderName: paymentAccountForm.accountHolderName.trim() || undefined,
        bankCode: paymentAccountForm.bankCode.trim() || undefined,
        bankName: paymentAccountForm.bankName.trim() || matchedBank?.name || undefined,
        description: paymentAccountForm.description.trim() || undefined,
        isActive: paymentAccountForm.isActive,
      },
      {
        onSuccess: () => {
          toast.success("Payment account created");
          setPaymentAccountForm(INITIAL_PAYMENT_ACCOUNT_FORM);
          setAccountDialogOpen(false);
        },
        onError: (error) => {
          toast.error(getErrorMessage(error, "Unable to create payment account"));
        },
      },
    );
  };

  const handleSplitAllocationChange = (
    index: number,
    field: keyof SplitAllocationForm,
    value: string | boolean,
  ) => {
    setSplitRuleForm((prev) => {
      const allocations = prev.allocations.map((allocation, idx) =>
        idx === index
          ? {
              ...allocation,
              [field]: field === "isPrimary" ? Boolean(value) : value,
            }
          : allocation,
      );
      return { ...prev, allocations };
    });
  };

  const handleAddAllocationRow = () => {
    setSplitRuleForm((prev) => ({
      ...prev,
      allocations: [...prev.allocations, { accountId: "", percentage: "0", isPrimary: false }],
    }));
  };

  const handleRemoveAllocationRow = (index: number) => {
    setSplitRuleForm((prev) => {
      if (prev.allocations.length === 1) return prev;
      return { ...prev, allocations: prev.allocations.filter((_, idx) => idx !== index) };
    });
  };

  const handleSplitRuleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!splitRuleForm.paymentTypeId) {
      toast.error("Select a payment type");
      return;
    }

    const allocations = splitRuleForm.allocations
      .map((allocation) => ({
        payment_account_id: allocation.accountId.trim(),
        split_percentage: Number(allocation.percentage),
        is_primary: allocation.isPrimary,
      }))
      .filter(
        (allocation) =>
          allocation.payment_account_id &&
          Number.isFinite(allocation.split_percentage) &&
          allocation.split_percentage > 0,
      );

    if (!allocations.length) {
      toast.error("Add at least one valid allocation");
      return;
    }

    const totalPercentage = allocations.reduce((sum, allocation) => sum + allocation.split_percentage, 0);
    if (totalPercentage > 100.5) {
      toast.error("Total split percentage cannot exceed 100%");
      return;
    }

    createSplitRuleMutation.mutate(
      {
        payment_type_id: splitRuleForm.paymentTypeId,
        allocations,
      },
      {
        onSuccess: () => {
          toast.success("Split rule created");
          setSplitRuleForm(INITIAL_SPLIT_FORM);
          setSplitDialogOpen(false);
        },
        onError: (error) => {
          toast.error(getErrorMessage(error, "Unable to create split rule"));
        },
      },
    );
  };

  const pendingDeleteAccount = paymentAccounts.find((account) => account.id === accountIdPendingDelete);
  const selectedAccount = selectedAccountQuery.data;
  const selectedAccountSummary = selectedAccountSummaryQuery.data;

  const selectedAccountSections = useMemo(() => {
    if (!selectedAccountId) return [];

    if (!selectedAccount) {
      return [
        {
          title: "Account overview",
          content: <p className="text-sm text-muted-foreground">Fetching account details.</p>,
        },
      ];
    }

    return [
      {
        title: "Account overview",
        content: (
          <InfoGrid
            rows={[
              { label: "Account name", value: selectedAccount.accountName },
              { label: "Account number", value: selectedAccount.accountNumber },
              { label: "Holder", value: selectedAccount.accountHolderName ?? "—" },
              { label: "Bank", value: selectedAccount.bankName ?? "—" },
              { label: "Bank code", value: selectedAccount.bankCode ?? "—" },
              { label: "Description", value: selectedAccount.description ?? "—" },
              { label: "Status", value: selectedAccount.isActive ? "Active" : "Inactive" },
              { label: "Created", value: formatDate(selectedAccount.createdAt) },
              { label: "Updated", value: formatDate(selectedAccount.updatedAt) },
            ]}
          />
        ),
        accent: true,
      },
      {
        title: "Summary",
        content: (
          <InfoGrid
            rows={[
              { label: "Balance", value: formatCurrency(selectedAccountSummary?.balance ?? null, "NGN") },
              { label: "Total inflow", value: formatCurrency(selectedAccountSummary?.totalInflow ?? null, "NGN") },
              { label: "Total outflow", value: formatCurrency(selectedAccountSummary?.totalOutflow ?? null, "NGN") },
              { label: "Last sync", value: formatDate(selectedAccountSummary?.lastSyncAt, "PPP p") },
            ]}
          />
        ),
      },
    ];
  }, [selectedAccount, selectedAccountId, selectedAccountSummary]);

  const selectedAccountActions = selectedAccount && canManage ? (
    <div className="flex flex-wrap items-center gap-2">
      <AppDialogActionButton
        variant="secondary"
        loading={syncPaymentAccountMutation.isPending}
        onClick={() => syncPaymentAccountMutation.mutate(selectedAccount.id)}
      >
        Sync
      </AppDialogActionButton>
      {/* Green fee / tee time overrides are per golfer (keyed by the
          golfer's account id), not per settlement account, so they can't be
          cleared from here. The API helpers (useDeleteGreenFeeOverride /
          useDeleteTeeTimeOverride) remain for a golfer-scoped screen. */}
      <AppDialogActionButton
        variant="danger"
        loading={
          deletePaymentAccountMutation.isPending &&
          deleteAccountDialogOpen &&
          accountIdPendingDelete === selectedAccount.id
        }
        onClick={() => openDeletePaymentAccountDialog(selectedAccount.id)}
      >
        Delete account
      </AppDialogActionButton>
    </div>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Payment setup" />
      <TabNav
        label="Section"
        tabs={SECTION_OPTIONS.map((o) => ({ label: o.label, value: o.id }))}
        value={activeSection}
        onChange={(v) => setActiveSection(v as SectionId)}
      />

      {activeSection === "types" ? (
        <AppDataTable<PaymentType>
          data={paymentTypes}
          columns={paymentTypeColumns}
          isLoading={paymentTypesQuery.isLoading}
          selection={{ getRowId: (row) => row.id, exportName: "payment-types" }}
          header={
            <div>
              <p className="text-sm font-semibold text-foreground">Payment types</p>
              <p className="text-xs text-muted-foreground">
                Memberships, tournaments, donations and more.
              </p>
            </div>
          }
          actions={
            canManage ? (
              <Button
                className="rounded-md bg-foreground px-5 text-white hover:bg-primary"
                onClick={() => setTypeDialogOpen(true)}
              >
                Add type
              </Button>
            ) : null
          }
          emptyState={{
            title: "No payment types",
            action: (
              canManage ? (
                <Button onClick={() => setTypeDialogOpen(true)} className="rounded-md bg-foreground text-white">
                  Create type
                </Button>
              ) : null
            ),
          }}
        />
      ) : null}

      {activeSection === "accounts" ? (
        <AppDataTable<PaymentAccount>
          data={paymentAccounts}
          columns={paymentAccountColumns}
          isLoading={paymentAccountsQuery.isLoading}
          selection={{
            getRowId: (row) => row.id,
            exportName: "payment-accounts",
            actions: canManage
              ? (rows, clear) => (
                  <BulkActionButton
                    rows={rows}
                    label="Delete"
                    done="deleted"
                    variant="destructive"
                    rowLabel={(row) => row.accountName ?? row.id}
                    run={(row) => deletePaymentAccountMutation.mutateAsync({ accountId: row.id, force: false })}
                    onDone={clear}
                  />
                )
              : undefined,
          }}
          onRowClick={(account) => setSelectedAccountId(account.id)}
          header={
            <div>
              <p className="text-sm font-semibold text-foreground">Payment accounts</p>
              <p className="text-xs text-muted-foreground">
                Bank accounts that receive payouts.
              </p>
            </div>
          }
          actions={
            canManage ? (
              <Button
                className="rounded-md bg-foreground px-5 text-white hover:bg-primary"
                onClick={() => setAccountDialogOpen(true)}
              >
                Add account
              </Button>
            ) : null
          }
          emptyState={{
            title: "No payment accounts",
            action: (
              canManage ? (
                <Button onClick={() => setAccountDialogOpen(true)} className="rounded-md bg-foreground text-white">
                  Create account
                </Button>
              ) : null
            ),
          }}
        />
      ) : null}

      {activeSection === "splits" ? (
        <AppDataTable<PaymentSplitRule>
          data={paymentSplitRules}
          columns={splitRuleColumns}
          isLoading={paymentSplitRulesQuery.isLoading}
          selection={{
            getRowId: (row) => row.id,
            exportName: "split-rules",
            actions: canManage
              ? (rows, clear) => (
                  <BulkActionButton
                    rows={rows}
                    label="Delete"
                    done="deleted"
                    variant="destructive"
                    rowLabel={(row) => row.paymentTypeId ?? row.id}
                    run={(row) => deletePaymentSplitRuleMutation.mutateAsync(row.id)}
                    onDone={clear}
                  />
                )
              : undefined,
          }}
          header={
            <div>
              <p className="text-sm font-semibold text-foreground">Split rules</p>
              <p className="text-xs text-muted-foreground">
                How each payment type is split between accounts.
              </p>
            </div>
          }
          actions={
            canManage ? (
              <Button
                className="rounded-md bg-foreground px-5 text-white hover:bg-primary"
                onClick={() => setSplitDialogOpen(true)}
              >
                New split rule
              </Button>
            ) : null
          }
          emptyState={{
            title: "No split rules",
            action: (
              canManage ? (
                <Button onClick={() => setSplitDialogOpen(true)} className="rounded-md bg-foreground text-white">
                  Create split rule
                </Button>
              ) : null
            ),
          }}
        />
      ) : null}

      <datalist id={BANK_DATALIST_ID}>
        {paymentBanks.map((bank) => (
          <option key={bank.code} value={bank.code}>
            {bank.name}
          </option>
        ))}
      </datalist>

      <AppFormDialog
        as="sheet"
        open={typeDialogOpen}
        onOpenChange={setTypeDialogOpen}
        title="Create payment type"
        onSubmit={handlePaymentTypeSubmit}
        submitLabel={createPaymentTypeMutation.isPending ? "Saving..." : "Save type"}
        isSubmitting={createPaymentTypeMutation.isPending}
      >
        <Field label="Name">
          <Input
            required
            value={paymentTypeForm.name}
            onChange={(event) =>
              setPaymentTypeForm((prev) => ({ ...prev, name: event.target.value }))
            }
            placeholder="e.g. Tournament entry"
          />
        </Field>
        <Field label="Code">
          <Input
            required
            value={paymentTypeForm.code}
            onChange={(event) =>
              setPaymentTypeForm((prev) => ({ ...prev, code: event.target.value }))
            }
            placeholder="tournament"
          />
        </Field>
        <Field label="Description">
          <Input
            value={paymentTypeForm.description}
            onChange={(event) =>
              setPaymentTypeForm((prev) => ({ ...prev, description: event.target.value }))
            }
            placeholder="Optional summary"
          />
        </Field>
        <label className="flex items-center gap-2 text-sm text-foreground">
          <Checkbox
            checked={paymentTypeForm.isActive}
            onCheckedChange={(checked) =>
              setPaymentTypeForm((prev) => ({ ...prev, isActive: Boolean(checked) }))
            }
          />
          <span>Mark as active</span>
        </label>
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={accountDialogOpen}
        onOpenChange={setAccountDialogOpen}
        title="Create payment account"
        onSubmit={handlePaymentAccountSubmit}
        submitLabel={createPaymentAccountMutation.isPending ? "Saving..." : "Save account"}
        isSubmitting={createPaymentAccountMutation.isPending}
      >
        <Field label="Account name">
          <Input
            required
            value={paymentAccountForm.accountName}
            onChange={(event) =>
              setPaymentAccountForm((prev) => ({ ...prev, accountName: event.target.value }))
            }
            placeholder="Club collections"
          />
        </Field>
        <Field label="Account number">
          <Input
            required
            value={paymentAccountForm.accountNumber}
            onChange={(event) =>
              setPaymentAccountForm((prev) => ({ ...prev, accountNumber: event.target.value }))
            }
            placeholder="0123456789"
          />
        </Field>
        <Field label="Account holder">
          <Input
            value={paymentAccountForm.accountHolderName}
            onChange={(event) =>
              setPaymentAccountForm((prev) => ({ ...prev, accountHolderName: event.target.value }))
            }
            placeholder="Optional"
          />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Bank code">
            <Input
              list={BANK_DATALIST_ID}
              value={paymentAccountForm.bankCode}
              onChange={(event) =>
                setPaymentAccountForm((prev) => ({ ...prev, bankCode: event.target.value }))
              }
              placeholder="058"
            />
          </Field>
          <Field label="Bank name">
            <Input
              value={paymentAccountForm.bankName}
              onChange={(event) =>
                setPaymentAccountForm((prev) => ({ ...prev, bankName: event.target.value }))
              }
              placeholder="GTBank"
            />
          </Field>
        </div>
        <Field label="Description">
          <Input
            value={paymentAccountForm.description}
            onChange={(event) =>
              setPaymentAccountForm((prev) => ({ ...prev, description: event.target.value }))
            }
            placeholder="Internal note"
          />
        </Field>
        <label className="flex items-center gap-2 text-sm text-foreground">
          <Checkbox
            checked={paymentAccountForm.isActive}
            onCheckedChange={(checked) =>
              setPaymentAccountForm((prev) => ({ ...prev, isActive: Boolean(checked) }))
            }
          />
          <span>Active account</span>
        </label>
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={splitDialogOpen}
        onOpenChange={setSplitDialogOpen}
        title="Create split rule"
        onSubmit={handleSplitRuleSubmit}
        submitLabel={createSplitRuleMutation.isPending ? "Saving..." : "Save split rule"}
        isSubmitting={createSplitRuleMutation.isPending}
      >
        <Field label="Payment type">
          <Select
            value={splitRuleForm.paymentTypeId}
            onValueChange={(value) =>
              setSplitRuleForm((prev) => ({ ...prev, paymentTypeId: value }))
            }
          >
            <SelectTrigger className="h-10 rounded-lg border border-primary/20 bg-card px-3 text-sm text-foreground">
              <SelectValue placeholder="Select payment type" />
            </SelectTrigger>
            <SelectContent className="rounded-lg border border-primary/20 bg-card">
              {paymentTypes.map((type) => (
                <SelectItem key={type.id} value={type.id}>
                  {type.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <div className="space-y-3">
          {splitRuleForm.allocations.map((allocation, index) => (
            <div
              key={`allocation-${index}`}
              className="rounded-lg border border-border bg-card p-3 text-sm text-foreground"
            >
              <Field label="Payment account">
                <Select
                  value={allocation.accountId}
                  onValueChange={(value) => handleSplitAllocationChange(index, "accountId", value)}
                >
                  <SelectTrigger className="h-10 rounded-lg border border-primary/20 bg-card px-3 text-sm">
                    <SelectValue placeholder="Select account" />
                  </SelectTrigger>
                  <SelectContent className="rounded-lg border border-primary/20 bg-card">
                    {paymentAccounts.map((account) => (
                      <SelectItem key={account.id} value={account.id}>
                        {account.accountName}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Split percentage">
                <Input
                  type="number"
                  min="0"
                  max="100"
                  step="0.5"
                  value={allocation.percentage}
                  onChange={(event) =>
                    handleSplitAllocationChange(index, "percentage", event.target.value)
                  }
                  placeholder="e.g. 60"
                />
              </Field>
              <label className="mt-3 flex items-center gap-2 text-xs text-foreground">
                <Checkbox
                  checked={allocation.isPrimary}
                  onCheckedChange={(checked) =>
                    handleSplitAllocationChange(index, "isPrimary", Boolean(checked))
                  }
                />
                <span>Primary account</span>
              </label>
              {splitRuleForm.allocations.length > 1 ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="mt-2 text-xs text-red-600"
                  onClick={() => handleRemoveAllocationRow(index)}
                >
                  Remove allocation
                </Button>
              ) : null}
            </div>
          ))}
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="rounded-lg border-dashed border-border text-xs text-foreground"
            onClick={handleAddAllocationRow}
          >
            Add allocation
          </Button>
        </div>
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={deleteAccountDialogOpen}
        onOpenChange={(open) => {
          if (!open) deletePaymentAccountMutation.reset();
          setDeleteAccountDialogOpen(open);
          if (!open) {
            setAccountIdPendingDelete(null);
          }
        }}
        title="Delete payment account?"
        description={pendingDeleteAccount ? (
          <>
            <strong>{pendingDeleteAccount.accountName} ({pendingDeleteAccount.accountNumber})</strong> will be removed. Review any split rules that use this account.
          </>
        ) : "Review any split rules that use this account."}
        onSubmit={submitDeletePaymentAccount}
        submitLabel="Delete account"
        cancelLabel="Cancel"
        isSubmitting={deletePaymentAccountMutation.isPending}
        error={deletePaymentAccountMutation.isError ? getErrorMessage(deletePaymentAccountMutation.error, "Unable to delete payment account") : undefined}
      />

      <AppFormDialog
        tone="danger"
        size="sm"
        open={deleteSplitRuleDialogOpen}
        onOpenChange={(open) => {
          if (!open) deletePaymentSplitRuleMutation.reset();
          setDeleteSplitRuleDialogOpen(open);
          if (!open) {
            setSplitRuleIdPendingDelete(null);
          }
        }}
        title="Delete split rule?"
        description="Future payments of this type will no longer use this split."
        onSubmit={submitDeletePaymentSplitRule}
        submitLabel="Delete split rule"
        cancelLabel="Cancel"
        isSubmitting={deletePaymentSplitRuleMutation.isPending}
        error={deletePaymentSplitRuleMutation.isError ? getErrorMessage(deletePaymentSplitRuleMutation.error, "Unable to delete split rule") : undefined}
      />

      <AppDetailDialog
        open={Boolean(selectedAccountId)}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedAccountId(null);
          }
        }}
        title={selectedAccount?.accountName ?? "Payment account"}
        description={selectedAccount?.accountNumber ?? "Selected payment account"}
        sections={selectedAccountSections}
        actions={selectedAccountActions}
        size="xl"
      />
    </div>
  );
}

type StatusPillProps = {
  active: boolean;
};

function StatusPill({ active }: StatusPillProps) {
  return (
    <span
      className={cn(
        "inline-flex min-w-[5rem] items-center justify-center rounded-full border px-3 py-1 text-[11px] font-semibold uppercase",
        active
          ? "border-primary/40 bg-muted text-primary"
          : "border-red-200 bg-red-100 text-red-700",
      )}
    >
      {active ? "Active" : "Inactive"}
    </span>
  );
}

type FieldProps = {
  label: string;
  children: ReactNode;
};

function Field({ label, children }: FieldProps) {
  return (
    <label className="grid gap-2 text-sm font-medium">
      {label}
      {children}
    </label>
  );
}

function formatDate(value?: string | null, pattern: string = "MMM d, yyyy") {
  return formatDateSafe(value, pattern);
}

function formatCurrency(amount?: number | null, currency?: string | null) {
  return formatCurrencySafe(amount, currency ?? "NGN");
}
