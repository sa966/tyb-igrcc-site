"use client";

import { PageTitle, RowMenu } from "@/components/ops/page-kit";
import { useListDetailHref } from "@/hooks/use-list-navigation";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { FilterSelect } from "@/components/ui/filter-select";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { updateTournament } from "@/api/agents/tournament";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";

import type { Tournament } from "@/api/schemas/tournament.schema";
import { formatDateSafe } from "@/lib/dates";
import { AppDataTable } from "@/components/ui/app-table";
import { AppDialogActionButton } from "@/components/ui/app-dialog";
import { useTournaments } from "@/hooks/api/use-tournaments";
import { DeleteTournamentDialog, type TournamentToDelete } from "@/components/tournaments/delete-tournament-dialog";
import { TournamentStatusBadge } from "@/components/tournaments/tournament-status-badge";
import { useCanManage } from "@/hooks/use-access";

export function TournamentsClient() {
  const canManage = useCanManage();
  const router = useRouter();
  const tournamentHref = useListDetailHref("/tournaments");
  const [deleteTarget, setDeleteTarget] = useState<TournamentToDelete | null>(null);
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 15);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const [statusFilter, setStatusFilter] = useUrlState("status", "all");
  const search = useDebouncedValue(searchTerm.trim());

  const tournamentsQuery = useTournaments({
    page,
    pageSize,
    search: search || undefined,
    status:
      statusFilter !== "all"
        ? (statusFilter as Tournament["status"])
        : undefined,
  });

  const tournaments = useMemo(
    () => tournamentsQuery.data?.items ?? [],
    [tournamentsQuery.data?.items],
  );

  const columns = useMemo<ColumnDef<Tournament>[]>(
    () => [
      {
        accessorKey: "name",
        header: "Tournament",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="text-sm font-semibold text-foreground">
              {row.original.name}
            </span>
            <span className="text-xs uppercase text-primary/60">
              {row.original.tournamentType?.replaceAll("_", " ") ?? "—"}
            </span>
          </div>
        ),
      },
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => (
          <TournamentStatusBadge status={row.original.status ?? "draft"} />
        ),
      },
      {
        id: "dates",
        header: "Schedule",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatRange(row.original)}
          </span>
        ),
      },
      {
        accessorKey: "numberOfRounds",
        header: "Rounds",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.numberOfRounds ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "maxParticipants",
        header: "Capacity",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.maxParticipants ?? "—"}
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
              { label: "Open", onSelect: () => router.push(tournamentHref(`/tournaments/${row.original.id}`)) },
              { label: "Edit", hidden: !canManage, onSelect: () => router.push(tournamentHref(`/tournaments/${row.original.id}/edit`)) },
              {
                label: "Delete",
                destructive: true,
                separated: true,
                hidden: !canManage,
                onSelect: () => setDeleteTarget({ id: row.original.id, name: row.original.name ?? "this tournament" }),
              },
            ]}
          />
        ),
      },
    ],
    [canManage, router, tournamentHref],
  );

  return (
    <div className="flex flex-col gap-6">
      <DeleteTournamentDialog tournament={deleteTarget} onClose={() => setDeleteTarget(null)} />
      <PageTitle
        title="Tournaments"
        actions={
          canManage ? (
            <AppDialogActionButton
              variant="primary"
              onClick={() => router.push(tournamentHref("/tournaments/new"))}
            >
              New tournament
            </AppDialogActionButton>
          ) : null
        }
      />

      <AppDataTable<Tournament>
        data={tournaments}
        columns={columns}
        isLoading={tournamentsQuery.isLoading}
        onRowClick={(tournament) => router.push(tournamentHref(`/tournaments/${tournament.id}`))}
        selection={{
          getRowId: (t) => t.id,
          exportName: "tournaments",
          actions: canManage
            ? (rows, clear) => (
                <>
                  {([
                    ["open_registration", "Open registration", "opened for registration"],
                    ["registration_closed", "Close registration", "closed for registration"],
                    ["completed", "Mark completed", "marked completed"],
                  ] as const).map(([status, label, done]) => (
                    <BulkActionButton
                      key={status}
                      rows={rows}
                      label={label}
                      done={done}
                      rowLabel={(t) => t.name ?? t.id}
                      run={(t) => updateTournament(t.id, { status })}
                      onDone={() => {
                        clear();
                        void tournamentsQuery.refetch();
                      }}
                    />
                  ))}
                </>
              )
            : undefined,
        }}
        search={{
          value: searchTerm,
          onChange: (value) => {
            setSearchTerm(value);
            setPage(1);
          },
          placeholder: "Search tournaments by name or type",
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
              { label: "All", value: "all" },
              { label: "Draft", value: "draft" },
              { label: "Open registration", value: "open_registration" },
              { label: "Registration closed", value: "registration_closed" },
              { label: "In progress", value: "in_progress" },
              { label: "Completed", value: "completed" },
              { label: "Cancelled", value: "cancelled" },
            ]}
          />
        }
        emptyState={{
          title: "No tournaments defined",
        }}
        pagination={{
          page: tournamentsQuery.data?.page ?? page,
          pageSize: tournamentsQuery.data?.pageSize ?? pageSize,
          total: tournamentsQuery.data?.total ?? tournaments.length,
          onPageChange: setPage,
          onPageSizeChange: (size) => {
            setPageSize(size);
            setPage(1);
          },
          showPageSizeControl: true,
          label: "Tournaments",
        }}
      />
    </div>
  );
}

function formatRange(tournament: Tournament) {
  const start = formatDateSafe(tournament.startDate, "MMM d, yyyy");
  if (tournament.startDate === tournament.endDate) return start;
  const end = formatDateSafe(tournament.endDate, "MMM d, yyyy");
  return `${start} – ${end}`;
}


