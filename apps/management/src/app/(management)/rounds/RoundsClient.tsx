"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle, RowMenu } from "@/components/ops/page-kit";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useCallback, useMemo, useState, type ReactNode } from "react";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import type { ColumnDef } from "@tanstack/react-table";
import { format } from "date-fns";
import { toast } from "sonner";

import { AppDataTable, AppTablePagination } from "@/components/ui/app-table";
import {
  AppDialogActionButton,
  AppDialogSection,
  AppFormDialog,
  AppSheet,
} from "@/components/ui/app-dialog";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { FilterSelect } from "@/components/ui/filter-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { StatusBadge } from "@/components/ui/status-badge";
import { InfoGrid } from "@/components/ui/info-grid";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type {
  Round,
  RoundParticipant,
  RoundScore,
} from "@/api/schemas/rounds.schema";
import {
  useAddRoundParticipants,
  useAddRoundScores,
  useCompleteRound,
  useCreateRound,
  useManagementRounds,
  useRemoveRoundParticipant,
  useRound,
  useRoundParticipants,
  useRoundScores,
  useUpdateRound,
} from "@/hooks/api/use-rounds";
import { useAccounts } from "@/hooks/api/use-accounts";
import { getErrorMessage } from "@/lib/errors";
import { armCompletionAudio, playCompletionChime } from "@/lib/audio";
import { useCanManage } from "@/hooks/use-access";

type RoundFormState = {
  name: string;
  type: string;
  holeType: string;
  holeCount: string;
  startDate: string;
  startTime: string;
  endDate: string;
  notes: string;
  participants: string;
};

const INITIAL_ROUND_FORM: RoundFormState = {
  name: "",
  type: "regular",
  holeType: "full_18",
  holeCount: "",
  startDate: "",
  startTime: "",
  endDate: "",
  notes: "",
  participants: "",
};

const INITIAL_SCORE_FORM = {
  accountId: "",
  holeNumber: "",
  strokes: "",
  notes: "",
};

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

export const RoundsClient = () => {
  const canManage = useCanManage();
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 15);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const [statusFilter, setStatusFilter] = useUrlState("status", "all");
  const [showForm, setShowForm] = useState(false);
  const { confirm, dialogProps } = useConfirm();
  const [formMode, setFormMode] = useState<"create" | "edit">("create");
  const [activeRoundId, setActiveRoundId] = useState<string | null>(null);
  const [editingRoundId, setEditingRoundId] = useState<string | null>(null);
  const [roundForm, setRoundForm] =
    useState<RoundFormState>(INITIAL_ROUND_FORM);
  const [selectedParticipantIds, setSelectedParticipantIds] = useState<
    string[]
  >([]);
  const [scoreForm, setScoreForm] = useState(INITIAL_SCORE_FORM);
  const [accountSearch, setAccountSearch] = useState("");
  const [formParticipantSearch, setFormParticipantSearch] = useState("");
  const [formSelectedParticipants, setFormSelectedParticipants] = useState<
    string[]
  >([]);

  const roundsQuery = useManagementRounds({
    page,
    pageSize,
    search: searchTerm.trim() || undefined,
    scope: "all",
    appOnly: true,
    isComplete:
      statusFilter === "all"
        ? undefined
        : statusFilter === "complete"
          ? "true"
          : statusFilter === "incomplete"
            ? "false"
            : undefined,
  });

  const createRoundMutation = useCreateRound();
  const updateRoundMutation = useUpdateRound();
  const completeRoundMutation = useCompleteRound();
  const addParticipantsMutation = useAddRoundParticipants();
  const removeParticipantMutation = useRemoveRoundParticipant();
  const addScoresMutation = useAddRoundScores();

  const rounds = roundsQuery.data?.items ?? [];

  const detailRoundQuery = useRound(activeRoundId ?? undefined);
  const participantsQuery = useRoundParticipants(activeRoundId ?? undefined);
  const scoresQuery = useRoundScores(activeRoundId ?? undefined);

  // Fetch accounts for detail dialog dropdowns
  const accountsQuery = useAccounts({
    page: 1,
    pageSize: 100,
    search: accountSearch.trim() || undefined,
    isActive: true,
  });

  // Fetch accounts for form dialog dropdowns
  const formAccountsQuery = useAccounts({
    page: 1,
    pageSize: 100,
    search: formParticipantSearch.trim() || undefined,
    isActive: true,
  });

  const accounts = useMemo(
    () => accountsQuery.data?.items ?? [],
    [accountsQuery.data?.items],
  );
  const formAccounts = useMemo(
    () => formAccountsQuery.data?.items ?? [],
    [formAccountsQuery.data?.items],
  );

  // Get participant account IDs to exclude from detail dialog dropdown
  const participantAccountIds = useMemo(() => {
    return new Set(
      (participantsQuery.data ?? []).map((p) => p.accountId).filter(Boolean),
    );
  }, [participantsQuery.data]);

  // Friendly lookup for participants (used in dialog + scores)
  const participantLookup = useMemo<
    Record<string, { name: string; email: string | null }>
  >(() => {
    const map: Record<string, { name: string; email: string | null }> = {};
    (participantsQuery.data ?? []).forEach((participant) => {
      const account = participant.account;
      const name =
        [
          account?.firstName ?? participant.firstName,
          account?.lastName ?? participant.lastName,
        ]
          .filter(Boolean)
          .join(" ") ||
        account?.username ||
        participant.username ||
        account?.email ||
        "Member";
      const key = participant.accountId ?? participant.id;
      if (key) {
        map[key] = {
          name,
          email: account?.email ?? null,
        };
      }
    });
    return map;
  }, [participantsQuery.data]);

  // Filter out already added participants from detail dialog
  const availableAccounts = useMemo(() => {
    return accounts.filter((account) => !participantAccountIds.has(account.id));
  }, [accounts, participantAccountIds]);

  // Filter out already selected participants from form dialog
  const availableFormAccounts = useMemo(() => {
    return formAccounts.filter(
      (account) => !formSelectedParticipants.includes(account.id),
    );
  }, [formAccounts, formSelectedParticipants]);

  const openCreateForm = () => {
    setFormMode("create");
    setEditingRoundId(null);
    setRoundForm(INITIAL_ROUND_FORM);
    setFormSelectedParticipants([]);
    setFormParticipantSearch("");
    setShowForm(true);
  };

  const openEditForm = (round: Round) => {
    setActiveRoundId(null);
    setEditingRoundId(round.id);
    setFormMode("edit");
    const participantIds = (round.participants ?? [])
      .map((participant) => participant.accountId)
      .filter(Boolean) as string[];
    setRoundForm({
      name: round.name ?? "",
      type: round.type ?? "regular",
      holeType: round.holeType ?? "full_18",
      holeCount: round.holeCount ? String(round.holeCount) : "",
      startDate: round.startDate ?? "",
      startTime: round.startTime ?? "",
      endDate: round.endDate ?? "",
      notes: round.notes ?? "",
      participants: participantIds.join("\n"), // Keep for backward compatibility
    });
    setFormSelectedParticipants(participantIds);
    setFormParticipantSearch("");
    setShowForm(true);
  };

  const handleRoundSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!roundForm.name.trim()) {
      toast.error("Round name is required");
      return;
    }

    // Use formSelectedParticipants if available, otherwise fall back to parsing textarea
    const participants =
      formSelectedParticipants.length > 0
        ? formSelectedParticipants
        : roundForm.participants
            .split(/\n|,/)
            .map((value) => value.trim())
            .filter(Boolean);

    const payload = {
      name: roundForm.name.trim(),
      type: roundForm.type || undefined,
      holeType: roundForm.holeType || undefined,
      holeCount: roundForm.holeCount ? Number(roundForm.holeCount) : undefined,
      startDate: roundForm.startDate || undefined,
      startTime: roundForm.startTime || undefined,
      endDate: roundForm.endDate || undefined,
      notes: roundForm.notes || undefined,
      participants: participants.length ? participants : undefined,
    };

    if (formMode === "create") {
      createRoundMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Round created");
          setShowForm(false);
          setRoundForm(INITIAL_ROUND_FORM);
          setFormSelectedParticipants([]);
          setFormParticipantSearch("");
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to create round")),
      });
    } else if (editingRoundId) {
      updateRoundMutation.mutate(
        {
          roundId: editingRoundId,
          payload,
        },
        {
          onSuccess: () => {
            toast.success("Round updated");
            setShowForm(false);
            setRoundForm(INITIAL_ROUND_FORM);
            setFormSelectedParticipants([]);
            setFormParticipantSearch("");
            setEditingRoundId(null);
          },
          onError: (error) =>
            toast.error(getErrorMessage(error, "Unable to update round")),
        },
      );
    }
  };

  const handleAddParticipants = () => {
    if (!activeRoundId) return;
    if (!selectedParticipantIds.length) {
      toast.error("Select at least one participant");
      return;
    }
    addParticipantsMutation.mutate(
      {
        roundId: activeRoundId,
        payload: { participants: selectedParticipantIds },
      },
      {
        onSuccess: () => {
          toast.success("Participants added");
          setSelectedParticipantIds([]);
          setAccountSearch("");
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to add participants")),
      },
    );
  };

  const handleRemoveParticipant = useCallback(
    (participantId: string, accountId: string | null, name: string) => {
      if (!activeRoundId) return;
      confirm({
        title: "Remove participant?",
        description: `${name} and any scores they recorded in this round will be removed.`,
        confirmLabel: "Remove participant",
        onConfirm: async () => {
          await removeParticipantMutation.mutateAsync({
            roundId: activeRoundId,
            participantId: accountId ?? participantId,
          });
          toast.success("Participant removed");
        },
      });
    },
    [activeRoundId, confirm, removeParticipantMutation],
  );

  const handleAddScore = () => {
    if (!activeRoundId) return;
    if (
      !scoreForm.accountId.trim() ||
      !scoreForm.holeNumber ||
      !scoreForm.strokes
    ) {
      toast.error("Account, hole number, and strokes are required");
      return;
    }
    addScoresMutation.mutate(
      {
        roundId: activeRoundId,
        payload: {
          scores: [
            {
              accountId: scoreForm.accountId.trim(),
              holeNumber: Number(scoreForm.holeNumber),
              strokes: Number(scoreForm.strokes),
              notes: scoreForm.notes.trim() || undefined,
            },
          ],
        },
      },
      {
        onSuccess: () => {
          toast.success("Score recorded");
          setScoreForm(INITIAL_SCORE_FORM);
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to add score")),
      },
    );
  };

  const columns = useMemo<ColumnDef<Round>[]>(() => {
    return [
      {
        accessorKey: "name",
        header: "Round",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="font-semibold text-foreground">
              {row.original.name ?? "Untitled"}
            </span>
          </div>
        ),
      },
      {
        accessorKey: "type",
        header: "Type",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.type ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "holeType",
        header: "Format",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.holeType?.replace("_", " ") ?? "—"}
          </span>
        ),
      },
      {
        id: "schedule",
        header: "Schedule",
        cell: ({ row }) => (
          <div className="text-sm text-foreground">
            {formatDate(row.original.startDate, row.original.startTime)}
          </div>
        ),
      },
      {
        id: "participants",
        header: "Participants",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.participants?.length ?? 0}
          </span>
        ),
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <RoundStatusBadge isComplete={Boolean(row.original.isComplete)} />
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
                label: "Details",
                onSelect: () => {
                  setActiveRoundId(row.original.id);
                  setSelectedParticipantIds([]);
                  setAccountSearch("");
                  setScoreForm(INITIAL_SCORE_FORM);
                },
              },
              { label: "Edit", hidden: !canManage, onSelect: () => openEditForm(row.original) },
              {
                label: "Mark complete",
                separated: true,
                hidden: !canManage || Boolean(row.original.isComplete),
                onSelect: () => {
                  void armCompletionAudio();
                  completeRoundMutation.mutate(row.original.id, {
                    onSuccess: () => {
                      void playCompletionChime();
                      toast.success("Round marked complete");
                    },
                    onError: (error) => toast.error(getErrorMessage(error, "Unable to complete round")),
                  });
                },
              },
            ]}
          />
        ),
      },
    ];
  }, [canManage, completeRoundMutation]);

  const detailSections = useMemo(() => {
    if (!detailRoundQuery.data) return [];
    const round = detailRoundQuery.data;
    return [
      {
        title: "Round summary",
        content: (
          <InfoGrid
            rows={[
              { label: "Name", value: round.name ?? "Untitled" },
              { label: "Type", value: round.type ?? "—" },
              { label: "Hole type", value: round.holeType ?? "—" },
              { label: "Hole count", value: round.holeCount ?? "—" },
              {
                label: "Start",
                value: formatDate(round.startDate, round.startTime),
              },
              { label: "End", value: formatDate(round.endDate) },
              { label: "Notes", value: round.notes ?? "—" },
            ]}
          />
        ),
      },
      {
        title: "Participants",
        content: (
          <ParticipantsPanel
            participants={participantsQuery.data ?? []}
            isLoading={participantsQuery.isLoading}
            onRemove={handleRemoveParticipant}
          />
        ),
      },
      {
        title: "Scores",
        content: (
          <ScoresPanel
            scores={scoresQuery.data ?? []}
            isLoading={scoresQuery.isLoading}
            participantLookup={participantLookup}
          />
        ),
      },
    ];
  }, [
    detailRoundQuery.data,
    participantsQuery.data,
    participantsQuery.isLoading,
    scoresQuery.data,
    scoresQuery.isLoading,
    participantLookup,
    handleRemoveParticipant,
  ]);

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="App rounds"
        actions={canManage ? <Button onClick={openCreateForm}>New round</Button> : null}
      />

      <AppDataTable<Round>
        data={rounds}
        columns={columns}
        isLoading={roundsQuery.isLoading}
        selection={{
          getRowId: (round) => round.id,
          exportName: "rounds",
          isRowSelectable: (round) => !canManage || !round.isComplete,
          actions: canManage
            ? (rows, clear) => (
                <BulkActionButton
                  rows={rows.filter((r) => !r.isComplete)}
                  label="Mark complete"
                  done="marked complete"
                  rowLabel={(r) => r.name ?? r.id}
                  run={(r) => completeRoundMutation.mutateAsync(r.id)}
                  onDone={clear}
                />
              )
            : undefined,
        }}
        search={{
          value: searchTerm,
          onChange: (value) => {
            setSearchTerm(value);
            setPage(1);
          },
          placeholder: "Search rounds",
        }}
        filters={
          <FilterSelect
            label="Status"
            value={statusFilter}
            onChange={(value) => {
              setStatusFilter(value);
              setPage(1);
            }}
            options={[
              { label: "All rounds", value: "all" },
              { label: "In progress", value: "incomplete" },
              { label: "Complete", value: "complete" },
            ]}
          />
        }
        onRowClick={(round) => {
          setActiveRoundId(round.id);
          setSelectedParticipantIds([]);
          setAccountSearch("");
          setScoreForm(INITIAL_SCORE_FORM);
        }}
        pagination={{
          page,
          pageSize,
          total: roundsQuery.data?.total ?? rounds.length,
          onPageChange: setPage,
          onPageSizeChange: (size) => {
            setPageSize(size);
            setPage(1);
          },
          showPageSizeControl: true,
        }}
        emptyState={{
          title: "No app rounds found",
        }}
      />

      <AppFormDialog
        as="sheet"
        open={showForm}
        onOpenChange={(open) => {
          setShowForm(open);
          if (!open) {
            setEditingRoundId(null);
          }
        }}
        title={formMode === "create" ? "Create round" : "Update round"}
        onSubmit={handleRoundSubmit}
        submitLabel={formMode === "create" ? "Create round" : "Save changes"}
        isSubmitting={
          createRoundMutation.isPending || updateRoundMutation.isPending
        }
      >
        <div className="grid gap-3">
          <Field label="Name">
            <Input
              required
              value={roundForm.name}
              onChange={(event) =>
                setRoundForm((prev) => ({ ...prev, name: event.target.value }))
              }
              placeholder="Saturday morning round"
            />
          </Field>
          <Field label="Hole type">
            <Select
              value={roundForm.holeType}
              onValueChange={(value) =>
                setRoundForm((prev) => ({ ...prev, holeType: value }))
              }
            >
              <SelectTrigger className="h-10 rounded-lg border border-primary/20 bg-card px-3 text-sm">
                <SelectValue placeholder="Select hole type" />
              </SelectTrigger>
              <SelectContent className="rounded-lg border border-primary/20 bg-card">
                <SelectItem value="full_18">Full 18</SelectItem>
                <SelectItem value="front_9">Front 9</SelectItem>
                <SelectItem value="back_9">Back 9</SelectItem>
              </SelectContent>
            </Select>
          </Field>
          <Field label="Hole count">
            <Input
              type="number"
              min="1"
              value={roundForm.holeCount}
              onChange={(event) =>
                setRoundForm((prev) => ({
                  ...prev,
                  holeCount: event.target.value,
                }))
              }
              placeholder="18"
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start date">
              <Input
                type="date"
                value={roundForm.startDate}
                onChange={(event) =>
                  setRoundForm((prev) => ({
                    ...prev,
                    startDate: event.target.value,
                  }))
                }
              />
            </Field>
            <Field label="Start time">
              <Input
                type="time"
                value={roundForm.startTime}
                onChange={(event) =>
                  setRoundForm((prev) => ({
                    ...prev,
                    startTime: event.target.value,
                  }))
                }
              />
            </Field>
          </div>
          <Field label="Notes">
            <textarea
              value={roundForm.notes}
              onChange={(event) =>
                setRoundForm((prev) => ({ ...prev, notes: event.target.value }))
              }
              className="min-h-[80px] rounded-lg border border-border bg-card px-3 py-2 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
              placeholder="Optional description"
            />
          </Field>
          <div className="grid gap-2">
            <h3 className="text-sm font-medium">Participants</h3>
            <div className="space-y-2">
              <div className="space-y-2">
                <Input
                  aria-label="Search accounts to add"
                  value={formParticipantSearch}
                  onChange={(event) =>
                    setFormParticipantSearch(event.target.value)
                  }
                  placeholder="Search accounts..."
                  className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                />
                <Select
                  value=""
                  onValueChange={(value) => {
                    if (value && !formSelectedParticipants.includes(value)) {
                      setFormSelectedParticipants((prev) => [...prev, value]);
                    }
                  }}
                >
                  <SelectTrigger aria-label="Add a participant" className="h-10 rounded-lg border border-border bg-card px-3 text-sm">
                    <SelectValue placeholder="Select an account to add..." />
                  </SelectTrigger>
                  <SelectContent className="max-h-[200px] rounded-lg border border-primary/20 bg-card">
                    {availableFormAccounts.length === 0 ? (
                      <div className="px-2 py-1.5 text-sm text-muted-foreground">
                        {formAccountsQuery.isLoading
                          ? "Loading accounts..."
                          : "No accounts available"}
                      </div>
                    ) : (
                      availableFormAccounts.map((account) => (
                        <SelectItem key={account.id} value={account.id}>
                          <div className="flex flex-col">
                            <span className="font-semibold">
                              {[account.firstName, account.lastName]
                                .filter(Boolean)
                                .join(" ") ||
                                account.username ||
                                account.email}
                            </span>
                            <span className="text-xs text-muted-foreground">
                              {account.email ??
                                account.username ??
                                "No email provided"}
                            </span>
                          </div>
                        </SelectItem>
                      ))
                    )}
                  </SelectContent>
                </Select>
              </div>
              {formSelectedParticipants.length > 0 && (
                <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-card p-2">
                  {formSelectedParticipants.map((accountId) => {
                    const account = formAccounts.find(
                      (a) => a.id === accountId,
                    );
                    const participantName = account
                      ? [account.firstName, account.lastName]
                          .filter(Boolean)
                          .join(" ") ||
                        account.username ||
                        account.email
                      : (participantLookup[accountId]?.name ??
                        "Selected account");
                    return (
                      <div
                        key={accountId}
                        className="flex items-center gap-1 rounded-full bg-muted px-2 py-1 text-xs"
                      >
                        <span className="text-foreground">
                          {participantName}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setFormSelectedParticipants((prev) =>
                              prev.filter((id) => id !== accountId),
                            );
                          }}
                          className="ml-1 text-destructive hover:text-destructive/80"
                        >
                          ×
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      </AppFormDialog>

      <AppSheet
        open={Boolean(activeRoundId)}
        onOpenChange={(open) => {
          if (!open) setActiveRoundId(null);
        }}
        title={detailRoundQuery.data?.name ?? "Round details"}
        size="xl"
        footer={
          canManage && detailRoundQuery.data && !detailRoundQuery.data.isComplete ? (
            <AppDialogActionButton
              loading={completeRoundMutation.isPending}
              onClick={() => {
                if (!activeRoundId) return;
                void armCompletionAudio();
                completeRoundMutation.mutate(activeRoundId, {
                  onSuccess: () => {
                    void playCompletionChime();
                    toast.success("Round completed");
                  },
                  onError: (error) =>
                    toast.error(
                      getErrorMessage(error, "Unable to complete round"),
                    ),
                });
              }}
            >
              Complete round
            </AppDialogActionButton>
          ) : null
        }
      >
        <div className="flex flex-col gap-5">
          {detailSections.map((section, index) => (
            <AppDialogSection
              key={`${section.title ?? "section"}-${index}`}
              title={section.title}
            >
              {section.content}
            </AppDialogSection>
          ))}
          {canManage ? (
            <>
              <AppDialogSection
                title="Manage participants"
              >
                <div className="space-y-3">
                  <div className="space-y-2">
                    <Label className="text-xs font-semibold text-foreground">
                      Search accounts
                    </Label>
                    <Input
                      value={accountSearch}
                      onChange={(event) => setAccountSearch(event.target.value)}
                      placeholder="Search by name, email, or username..."
                      className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label className="text-xs font-semibold text-foreground">
                      Select participants
                    </Label>
                    <Select
                      value=""
                      onValueChange={(value) => {
                        if (value && !selectedParticipantIds.includes(value)) {
                          setSelectedParticipantIds((prev) => [...prev, value]);
                        }
                      }}
                    >
                      <SelectTrigger className="h-10 rounded-lg border border-border bg-card px-3 text-sm">
                        <SelectValue placeholder="Select an account to add..." />
                      </SelectTrigger>
                      <SelectContent className="max-h-[200px] rounded-lg border border-primary/20 bg-card">
                        {availableAccounts.length === 0 ? (
                          <div className="px-2 py-1.5 text-sm text-muted-foreground">
                            {accountsQuery.isLoading
                              ? "Loading accounts..."
                              : "No accounts available"}
                          </div>
                        ) : (
                          availableAccounts.map((account) => (
                            <SelectItem key={account.id} value={account.id}>
                              <div className="flex flex-col">
                                <span className="font-semibold">
                                  {[account.firstName, account.lastName]
                                    .filter(Boolean)
                                    .join(" ") ||
                                    account.username ||
                                    account.email}
                                </span>
                                <span className="text-xs text-muted-foreground">
                                  {account.email ??
                                    account.username ??
                                    "No email provided"}
                                </span>
                              </div>
                            </SelectItem>
                          ))
                        )}
                      </SelectContent>
                    </Select>
                    {selectedParticipantIds.length > 0 && (
                      <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-card p-2">
                        {selectedParticipantIds.map((accountId) => {
                          const account = accounts.find((a) => a.id === accountId);
                          const participantName = account
                            ? [account.firstName, account.lastName]
                                .filter(Boolean)
                                .join(" ") ||
                              account.username ||
                              account.email
                            : (participantLookup[accountId]?.name ??
                              "Selected account");
                          return (
                            <div
                              key={accountId}
                              className="flex items-center gap-1 rounded-full bg-muted px-2 py-1 text-xs"
                            >
                              <span className="text-foreground">
                                {participantName}
                              </span>
                              <button
                                type="button"
                                onClick={() => {
                                  setSelectedParticipantIds((prev) =>
                                    prev.filter((id) => id !== accountId),
                                  );
                                }}
                                className="ml-1 text-destructive hover:text-destructive/80"
                              >
                                ×
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                  <Button
                    type="button"
                    className="w-full rounded-md bg-foreground text-white hover:bg-primary"
                    disabled={
                      addParticipantsMutation.isPending ||
                      selectedParticipantIds.length === 0
                    }
                    onClick={handleAddParticipants}
                  >
                    {addParticipantsMutation.isPending
                      ? "Adding..."
                      : `Add ${selectedParticipantIds.length} participant${selectedParticipantIds.length !== 1 ? "s" : ""}`}
                  </Button>
                </div>
              </AppDialogSection>
              <AppDialogSection
                title="Record score"
              >
                <div className="space-y-3">
                  <div className="space-y-2">
                    <Label className="text-xs font-semibold text-foreground">
                      Account
                    </Label>
                    <Select
                      value={scoreForm.accountId}
                      onValueChange={(value) =>
                        setScoreForm((prev) => ({ ...prev, accountId: value }))
                      }
                    >
                      <SelectTrigger className="h-10 rounded-lg border border-border bg-card px-3 text-sm">
                        <SelectValue placeholder="Select an account..." />
                      </SelectTrigger>
                      <SelectContent className="max-h-[200px] rounded-lg border border-primary/20 bg-card">
                        {(participantsQuery.data ?? []).length === 0 ? (
                          <div className="px-2 py-1.5 text-sm text-muted-foreground">
                            {participantsQuery.isLoading
                              ? "Loading participants..."
                              : "No participants available"}
                          </div>
                        ) : (
                          (participantsQuery.data ?? []).map((participant) => {
                            const participantId =
                              participant.accountId ?? participant.id ?? "";
                            const account = participant.account;
                            const displayName =
                              [
                                account?.firstName ?? participant.firstName,
                                account?.lastName ?? participant.lastName,
                              ]
                                .filter(Boolean)
                                .join(" ") ||
                              account?.username ||
                              participant.username ||
                              account?.email ||
                              participantId;
                            if (!participantId) return null;
                            return (
                              <SelectItem key={participantId} value={participantId}>
                                <div className="flex flex-col">
                                  <span className="font-semibold">
                                    {displayName}
                                  </span>
                                  <span className="text-xs text-muted-foreground">
                                    {account?.email ??
                                      participant.username ??
                                      "Round participant"}
                                  </span>
                                </div>
                              </SelectItem>
                            );
                          })
                        )}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-2">
                      <Label className="text-xs font-semibold text-foreground">
                        Hole
                      </Label>
                      <Input
                        type="number"
                        min="1"
                        value={scoreForm.holeNumber}
                        onChange={(event) =>
                          setScoreForm((prev) => ({
                            ...prev,
                            holeNumber: event.target.value,
                          }))
                        }
                        placeholder="Hole number"
                        className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label className="text-xs font-semibold text-foreground">
                        Strokes
                      </Label>
                      <Input
                        type="number"
                        min="0"
                        value={scoreForm.strokes}
                        onChange={(event) =>
                          setScoreForm((prev) => ({
                            ...prev,
                            strokes: event.target.value,
                          }))
                        }
                        placeholder="Strokes"
                        className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label className="text-xs font-semibold text-foreground">
                      Notes (optional)
                    </Label>
                    <Input
                      value={scoreForm.notes}
                      onChange={(event) =>
                        setScoreForm((prev) => ({
                          ...prev,
                          notes: event.target.value,
                        }))
                      }
                      placeholder="Additional notes..."
                      className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                    />
                  </div>
                  <Button
                    type="button"
                    className="w-full rounded-md bg-foreground text-white hover:bg-primary"
                    disabled={
                      addScoresMutation.isPending ||
                      !scoreForm.accountId ||
                      !scoreForm.holeNumber ||
                      !scoreForm.strokes
                    }
                    onClick={handleAddScore}
                  >
                    {addScoresMutation.isPending ? "Recording..." : "Record score"}
                  </Button>
                </div>
              </AppDialogSection>
            </>
          ) : null}
        </div>
      </AppSheet>
      <ConfirmDialog {...dialogProps} />
    </div>
  );
};




function ParticipantsPanel({
  participants,
  isLoading,
  onRemove,
}: {
  participants: RoundParticipant[];
  isLoading: boolean;
  onRemove: (participantId: string, accountId: string | null, name: string) => void;
}) {
  const canManage = useCanManage();
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading participants…</p>;
  }
  if (!participants.length) {
    return <p className="text-sm text-muted-foreground">No participants yet.</p>;
  }
  return (
    <ul className="divide-y divide-border rounded-lg border border-border bg-card">
      {participants.map((participant) => {
        const account = participant.account;
        const displayName = account
          ? [account.firstName, account.lastName].filter(Boolean).join(" ") ||
            account.username ||
            account.email ||
            "Unknown"
          : [participant.firstName, participant.lastName]
              .filter(Boolean)
              .join(" ") ||
            participant.username ||
            "Unknown";
        const displayEmail = account?.email || "";
        const participantKey =
          participant.accountId || participant.id || displayName;

        return (
          <li
            key={participantKey}
            className="flex items-center justify-between px-3 py-2 text-sm text-foreground"
          >
            <div className="flex flex-col">
              <AccountLink accountId={participant.accountId ?? account?.id}>{displayName}</AccountLink>
              {displayEmail && (
                <span className="text-xs text-muted-foreground">
                  {displayEmail}
                </span>
              )}
            </div>
            {participant.id && canManage && (
              <Button
                variant="ghost"
                size="sm"
                className="text-xs text-red-600"
                onClick={() => onRemove(participant.id!, participant.accountId ?? account?.id ?? null, displayName)}
              >
                Remove
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function ScoresPanel({
  scores,
  isLoading,
  participantLookup,
}: {
  scores: RoundScore[];
  isLoading: boolean;
  participantLookup: Record<string, { name: string; email: string | null }>;
}) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const visibleScores = useMemo(() => {
    const start = (page - 1) * pageSize;
    return scores.slice(start, start + pageSize);
  }, [scores, page, pageSize]);

  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading scores…</p>;
  }
  if (!scores.length) {
    return <p className="text-sm text-muted-foreground">No scores recorded.</p>;
  }
  return (
    <div className="space-y-3">
      <div className="overflow-hidden rounded-lg border border-border bg-card">
        <table className="w-full text-left text-sm text-foreground">
          <thead className="bg-muted text-xs uppercase text-muted-foreground">
            <tr>
              <th className="px-3 py-2">Account</th>
              <th className="px-3 py-2">Hole</th>
              <th className="px-3 py-2">Strokes</th>
              <th className="px-3 py-2">Notes</th>
            </tr>
          </thead>
          <tbody>
            {visibleScores.map((score) => {
              const lookupKey = score.accountId ?? "";
              const participantInfo = lookupKey
                ? participantLookup[lookupKey]
                : undefined;
              const displayName = participantInfo?.name ?? "Unassigned";
              const displayEmail = participantInfo?.email ?? null;

              return (
                <tr
                  key={
                    score.id ??
                    `${score.accountId}-${score.holeNumber}-${score.createdAt}`
                  }
                >
                  <td className="px-3 py-2">
                    <div className="flex flex-col">
                      <AccountLink accountId={score.accountId ?? score.account?.id}>
                        {displayName}
                      </AccountLink>
                      {displayEmail && (
                        <span className="text-xs text-muted-foreground">
                          {displayEmail}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2">{score.holeNumber ?? "—"}</td>
                  <td className="px-3 py-2">{score.strokes ?? "—"}</td>
                  <td className="px-3 py-2 text-xs text-muted-foreground">
                    {score.notes ?? "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <AppTablePagination
        page={page}
        pageSize={pageSize}
        total={scores.length}
        onPageChange={setPage}
        onPageSizeChange={(size) => {
          setPageSize(size);
          setPage(1);
        }}
        pageSizeOptions={[10, 20, 50, 100]}
        showPageSizeControl
        label="Scores"
      />
    </div>
  );
}

function RoundStatusBadge({ isComplete }: { isComplete: boolean }) {
  return (
    <StatusBadge tone={isComplete ? "success" : "accent"}>
      {isComplete ? "Complete" : "In progress"}
    </StatusBadge>
  );
}

function formatDate(date?: string | null, time?: string | null) {
  if (!date) return "—";
  try {
    return format(
      new Date(`${date}${time ? `T${time}` : ""}`),
      time ? "PP • p" : "PP",
    );
  } catch {
    return date;
  }
}
