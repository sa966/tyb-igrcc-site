"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";

import type { TournamentRegistration } from "@/api/schemas/tournament.schema";
import { AppDataTable, type PaginationConfig } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ConfirmShell } from "@/components/ui/app-dialog";
import { formatDateSafe } from "@/lib/dates";
import { getErrorMessage } from "@/lib/errors";
import { updateRegistrationScoringPermissions } from "@/api/agents/tournament";
import { downloadPdf } from "@/lib/export-pdf";
import { PlayerScorecardDialog } from "@/app/scoreboard/player-scorecard-dialog";
import {
  useRemoveRegistration,
  useRemovePlayerScore,
  useUpdateRegistrationDetails,
  useRegistrationsRefresh,
  useUpdateRegistrationRoles,
} from "@/hooks/api/use-tournaments";

const ALL_ROLES = ["player", "marshal", "official", "spectator"] as const;

function playingHandicapOf(r: TournamentRegistration): number | null {
  const v = r.playingHandicap ?? r.playing_handicap;
  if (v == null) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

type Status = NonNullable<TournamentRegistration["status"]>;

export function registrationRole(r: TournamentRegistration): string {
  return (r.registrationRole ?? r.registration_role ?? "player").toLowerCase();
}

export function registrationName(r: TournamentRegistration): string {
  const full = [r.firstName, r.lastName].filter(Boolean).join(" ").trim();
  return full || r.username || r.email || r.tybid || r.accountId || r.account_id || "Unnamed account";
}

/** The name this person has on the draw sheet (tournament only), when one was set. */
const EDIT_INPUT = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm";

export function registrationDrawName(r: TournamentRegistration): string {
  const meta = registrationMeta(r);
  const name = meta.displayName ?? meta.display_name;
  return typeof name === "string" ? name.trim() : "";
}

/** Parsed registration metadata (tolerates a JSON string or null). */
function registrationMeta(r: TournamentRegistration): Record<string, unknown> {
  const meta = r.registrationMetadata;
  if (meta && typeof meta === "object") return meta as Record<string, unknown>;
  if (typeof meta === "string") {
    try {
      const parsed: unknown = JSON.parse(meta);
      return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed as Record<string, unknown> : {};
    } catch {
      return {};
    }
  }
  return {};
}

export function registrationTeeTime(r: TournamentRegistration): string {
  const m = registrationMeta(r);
  const time = m.teeTime ?? m.tee_time;
  return typeof time === "string" ? time.trim() : "";
}

/** The player's tee time and group position from the draw, e.g. "6:00 AM · P2". */
export function teeLabel(r: TournamentRegistration): string {
  const m = registrationMeta(r);
  const pos = m.position != null && m.position !== "" ? `P${m.position}` : "";
  return [registrationTeeTime(r), pos].filter(Boolean).join(" · ");
}

/**
 * Search across the WHOLE registration list (not just the page on screen):
 * every word typed must appear in the name, draw name, email, phone, TYB ID,
 * role, team, status or registration number.
 */
export function registrationMatchesQuery(r: TournamentRegistration, query: string): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const hay = [
    registrationName(r),
    registrationDrawName(r),
    r.username,
    r.email,
    r.phoneNumber,
    r.tybid,
    r.registrationNumber,
    registrationRole(r),
    r.teamName ?? r.team_name,
    r.status,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return words.every((w) => hay.includes(w));
}

/** Holes a marshal/official may score. Empty scope holes mean all holes. */
export function registrationHoles(r: unknown): { hasScope: boolean; holes: number[] } {
  const source = r as { scoringScopes?: unknown[]; scoring_scopes?: unknown[]; scopes?: unknown[] };
  const raw = (source.scoringScopes ?? source.scoring_scopes ?? source.scopes ?? []) as Array<Record<string, unknown>>;
  if (!Array.isArray(raw) || raw.length === 0) return { hasScope: false, holes: [] };
  const holes = Array.from(
    new Set(
      raw.flatMap((scope) => {
        const hn = (scope.holeNumbers ?? scope.hole_numbers ?? []) as unknown;
        return Array.isArray(hn) ? hn.map(Number).filter((n) => Number.isFinite(n)) : [];
      }),
    ),
  ).sort((a, b) => a - b);
  return { hasScope: true, holes };
}

export function holesLabel(r: TournamentRegistration): string {
  if (!["marshal", "official"].includes(registrationRole(r))) return "";
  const { hasScope, holes } = registrationHoles(r);
  if (!hasScope) return "Not assigned";
  if (holes.length === 0) return "All holes";
  return holes.join(", ");
}

function teamNameFor(r: TournamentRegistration, teamNameById?: Map<string, string>): string {
  const teamId = r.teamId ?? r.team_id ?? "";
  return r.teamName ?? r.team_name ?? teamNameById?.get(teamId) ?? "";
}

function exportRow(r: TournamentRegistration, teamNameById?: Map<string, string>) {
  return {
    Name: registrationName(r),
    Email: r.email ?? "",
    TYBID: r.tybid ?? "",
    Role: registrationRole(r),
    Handicap: r.handicapAtRegistration ?? "",
    "Playing handicap": playingHandicapOf(r) ?? "",
    Category: r.division ?? "",
    "Tee time": teeLabel(r),
    Holes: holesLabel(r),
    Status: r.status ?? "pending",
    Team: teamNameFor(r, teamNameById),
    "Assigned holes": holesLabel(r),
    "Registration #": r.registrationNumber ?? "",
    "Payment status": r.paymentStatus ?? "",
  };
}

function download(name: string, records: Array<Record<string, unknown>>) {
  const headers = Object.keys(records[0] ?? {});
  const cell = (v: unknown) => {
    const text = v == null ? "" : String(v);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const csv = [headers.map(cell).join(","), ...records.map((r) => headers.map((h) => cell(r[h])).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

/** CSV of every player (name, handicap…) or every marshal/official with their holes. */
export function exportRegistrationsCsv(
  registrations: TournamentRegistration[],
  kind: "players" | "marshals",
  fileName: string,
  teamNameById?: Map<string, string>,
): number {
  const rows = registrations.filter((r) =>
    kind === "marshals" ? ["marshal", "official"].includes(registrationRole(r)) : registrationRole(r) === "player",
  );
  if (rows.length > 0) download(`${fileName}-${kind}`, rows.map((r) => exportRow(r, teamNameById)));
  return rows.length;
}

/** Columns kept out of each PDF (the CSV keeps every column). A marshal sheet is
 *  about who covers which holes, so no role, handicap or TYB ID there. */
const PDF_HIDDEN: Record<"players" | "marshals", string[]> = {
  players: ["Role", "Assigned holes", "Registration #", "Payment status"],
  marshals: ["Role", "Handicap", "Playing handicap", "TYBID", "Team", "Registration #", "Payment status"],
};

const PDF_ORDER: Record<"players" | "marshals", string[]> = {
  players: ["Name", "TYBID", "Handicap", "Playing handicap", "Category", "Tee time", "Holes"],
  marshals: ["Name", "Email", "Assigned holes", "Status"],
};

/** Branded PDF of the same rows: club header, the tournament's uploaded logos, striped table, page footer. */
export async function exportRegistrationsPdf(
  registrations: TournamentRegistration[],
  kind: "players" | "marshals",
  fileName: string,
  tournamentName?: string,
  teamNameById?: Map<string, string>,
  logoUrls?: string[],
): Promise<number> {
  const rows = registrations.filter((r) =>
    kind === "marshals" ? ["marshal", "official"].includes(registrationRole(r)) : registrationRole(r) === "player",
  );
  if (rows.length > 0) {
    await downloadPdf(
      `${fileName}-${kind}`,
      kind === "marshals" ? "Marshals and officials" : "Players",
      rows.map((r) => exportRow(r, teamNameById)),
      undefined,
      {
        heading: tournamentName,
        logos: logoUrls,
        hideColumns: PDF_HIDDEN[kind],
        columnOrder: PDF_ORDER[kind],
      },
    );
  }
  return rows.length;
}

export function RegistrationsTable({
  registrations,
  isLoading,
  emptyMessage = "No registrations yet.",
  teamNameById,
  exportName = "registrations",
  tournamentId,
  tournamentName,
  pagination,
  filters,
  toolbar,
  readOnly,
  searchQuery,
  onSearchQueryChange,
  onSetStatus,
  onConfirmPayment,
  onPermissions,
}: {
  registrations: TournamentRegistration[];
  isLoading?: boolean;
  emptyMessage?: string;
  teamNameById?: Map<string, string>;
  exportName?: string;
  /** Enables Remove / Edit role / Playing handicap (needs the tournament to refresh). */
  tournamentId?: string;
  tournamentName?: string;
  pagination?: PaginationConfig;
  filters?: React.ReactNode;
  toolbar?: React.ReactNode;
  readOnly?: boolean;
  /** Controlled search over ALL registrations: the page filters the full list, then pages it. */
  searchQuery?: string;
  onSearchQueryChange?: (query: string) => void;
  /** Bulk/row status change (confirm / waitlist). Removing is separate. */
  onSetStatus?: (rows: TournamentRegistration[], status: Status, done: () => void) => void;
  onConfirmPayment?: (r: TournamentRegistration) => void;
  onPermissions?: (r: TournamentRegistration) => void;
}) {
  const removeMutation = useRemoveRegistration();
  const rolesMutation = useUpdateRegistrationRoles();
  const [removing, setRemoving] = useState<{ rows: TournamentRegistration[]; done: () => void; force: boolean; note?: string } | null>(null);
  const [roleEdit, setRoleEdit] = useState<{ rows: TournamentRegistration[]; done: () => void; roles: string[] } | null>(null);
  const detailsMutation = useUpdateRegistrationDetails();
  const refreshRegistrations = useRegistrationsRefresh();
  const [detailsEdit, setDetailsEdit] = useState<{
    row: TournamentRegistration; name: string; index: string; playing: string; teeTime: string; position: string;
    roles: string[]; holes: string; origRoles: string[];
  } | null>(null);
  const canEdit = !readOnly && Boolean(tournamentId);
  const [scoresFor, setScoresFor] = useState<TournamentRegistration | null>(null);
  const removeScore = useRemovePlayerScore(tournamentId ?? "");

  async function runRemove() {
    if (!removing) return;
    const { rows, done, force } = removing;
    const blocked: TournamentRegistration[] = [];
    let removed = 0;
    let otherError: string | null = null;
    for (const r of rows) {
      try {
        await removeMutation.mutateAsync({ registrationId: r.id, force, tournamentId });
        removed += 1;
      } catch (error) {
        const status = (error as { response?: { status?: number } })?.response?.status;
        if (status === 409 && !force) blocked.push(r);
        else otherError = getErrorMessage(error, "Could not remove");
      }
    }
    if (removed) toast.success(`${removed} removed from the tournament`);
    if (otherError) toast.error(otherError);
    if (blocked.length) {
      // Someone with scores on the board: ask before deleting those scores too.
      setRemoving({
        rows: blocked,
        done,
        force: true,
        note: `${blocked.map(registrationName).join(", ")} ${blocked.length === 1 ? "has" : "have"} recorded scores. Removing also deletes those scores from the leaderboard.`,
      });
      return;
    }
    setRemoving(null);
    done();
  }

  async function runRoles() {
    if (!roleEdit) return;
    const { rows, done, roles } = roleEdit;
    const results = await Promise.allSettled(
      rows.map((r) => rolesMutation.mutateAsync({ registrationId: r.id, roles, tournamentId })),
    );
    const failed = results.filter((x) => x.status === "rejected").length;
    if (failed) toast.error(`${failed} of ${rows.length} could not be updated`);
    else toast.success(`Role updated for ${rows.length} ${rows.length === 1 ? "person" : "people"}`);
    setRoleEdit(null);
    done();
  }


  async function runDetails() {
    if (!detailsEdit) return;
    const d = detailsEdit;
    const num = (v: string) => (v.trim() === "" ? undefined : Number(v));
    if ([d.index, d.playing, d.position].some((v) => v.trim() !== "" && !Number.isFinite(Number(v)))) {
      toast.error("Handicap and position must be numbers");
      return;
    }
    try {
      await detailsMutation.mutateAsync({
        registrationId: d.row.id,
        tournamentId,
        payload: {
          first_name: d.name.trim() || undefined,
          handicap_index: num(d.index),
          playing_handicap: num(d.playing),
          tee_time: d.teeTime.trim() === "" ? null : d.teeTime.trim(),
          position: num(d.position),
        },
      });
      // Role change
      const rolesChanged =
        d.roles.length !== d.origRoles.length || d.roles.some((x) => !d.origRoles.includes(x));
      if (rolesChanged && d.roles.length > 0) {
        await rolesMutation.mutateAsync({ registrationId: d.row.id, roles: d.roles, tournamentId });
      }
      // Holes for a marshal / official
      if (d.roles.includes("marshal") || d.roles.includes("official")) {
        const holeNums = d.holes
          .split(/[,\s]+/)
          .map((x) => Number(x))
          .filter((n) => Number.isInteger(n) && n >= 1 && n <= 18);
        await updateRegistrationScoringPermissions(d.row.id, {
          scopes: [{ scopeType: "tournament", teamId: undefined, playerAccountId: undefined, holeNumbers: holeNums.length > 0 ? holeNums : undefined }],
        });
      }
      await refreshRegistrations(tournamentId);
      toast.success("Player updated");
      setDetailsEdit(null);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not update the player"));
    }
  }

  async function setEntryStatus(rows: TournamentRegistration[], status: "dq" | "nr" | "clear") {
    let updated = 0;
    for (const r of rows) {
      try {
        await detailsMutation.mutateAsync({
          registrationId: r.id,
          tournamentId,
          payload: { entry_status: status === "clear" ? "" : status },
        });
        updated += 1;
      } catch (error) {
        toast.error(getErrorMessage(error, `Could not set ${status.toUpperCase()}`));
      }
    }
    if (updated) {
      const label = status === "dq" ? "Disqualified" : status === "nr" ? "Non-Return" : "Cleared";
      toast.success(`${updated} player${updated > 1 ? "s" : ""} marked ${label}`);
      await refreshRegistrations(tournamentId);
    }
  }

  const openDetails = (r: TournamentRegistration) => {
    const m = registrationMeta(r);
    const roles = r.roles && r.roles.length > 0 ? [...r.roles] : [registrationRole(r)];
    const scopeHoles = (r.scoringScopes ?? [])
      .flatMap((sc) => sc.holeNumbers ?? [])
      .filter((h): h is number => typeof h === "number");
    setDetailsEdit({
      row: r,
      name: registrationName(r),
      index: r.handicapAtRegistration != null ? String(r.handicapAtRegistration) : "",
      playing: playingHandicapOf(r) != null ? String(playingHandicapOf(r)) : "",
      teeTime: String(m.teeTime ?? m.tee_time ?? ""),
      position: m.position != null && m.position !== "" ? String(m.position) : "",
      roles,
      origRoles: roles,
      holes: [...new Set(scopeHoles)].sort((a, b) => a - b).join(", "),
    });
  };

  const columns: ColumnDef<TournamentRegistration, unknown>[] = [
    {
      id: "name",
      header: "Name",
      cell: ({ row }) => (
        <div className="flex min-w-0 flex-col">
          <AccountLink accountId={row.original.accountId ?? row.original.account_id} className="truncate text-sm">
            {registrationName(row.original)}
          </AccountLink>
          {registrationDrawName(row.original) && registrationDrawName(row.original) !== registrationName(row.original) ? (
            <span className="truncate text-xs text-emerald-700 dark:text-emerald-400">Draw: {registrationDrawName(row.original)}</span>
          ) : null}
          {row.original.registrationNumber ? (
            <span className="text-xs text-muted-foreground">#{row.original.registrationNumber}</span>
          ) : null}
        </div>
      ),
    },
    {
      id: "role",
      header: "Role",
      cell: ({ row }) => <span className="text-xs font-semibold capitalize">{registrationRole(row.original)}</span>,
    },
    {
      id: "handicap",
      header: "Index",
      meta: { align: "right" },
      cell: ({ row }) => <span className="text-xs">{row.original.handicapAtRegistration ?? "—"}</span>,
    },
    {
      id: "playingHandicap",
      header: "Playing hcp",
      meta: { align: "right" },
      cell: ({ row }) => {
        const v = playingHandicapOf(row.original);
        return <span className="text-xs">{v ?? "—"}</span>;
      },
    },
    {
      id: "category",
      header: "Category",
      cell: ({ row }) => <span className="text-xs">{row.original.division ?? "—"}</span>,
    },
    {
      id: "teeTime",
      header: "Tee time",
      cell: ({ row }) => <span className="whitespace-nowrap text-xs">{teeLabel(row.original) || "—"}</span>,
    },
    {
      id: "holes",
      header: "Holes",
      cell: ({ row }) => <span className="whitespace-nowrap text-xs">{holesLabel(row.original) || "—"}</span>,
    },
    {
      id: "registered",
      header: "Registered",
      cell: ({ row }) => (
        <span className="whitespace-nowrap text-xs text-muted-foreground">
          {formatDateSafe(row.original.registeredAt ?? row.original.createdAt, "MMM d, yyyy")}
        </span>
      ),
    },
  ];

  if (!readOnly && (onConfirmPayment || onPermissions || canEdit)) {
    columns.push({
      id: "actions",
      header: "",
      cell: ({ row }) => {
        const r = row.original;
        return (
          <div className="flex justify-end gap-1">
            {canEdit ? (
              <>
                {registrationRole(r) === "player" || (r.roles ?? []).includes("player") ? (
                  <Button type="button" variant="ghost" size="sm" onClick={() => setScoresFor(r)}>
                    Scores
                  </Button>
                ) : null}
                <Button type="button" variant="ghost" size="sm" onClick={() => openDetails(r)}>
                  Edit
                </Button>
                <Button type="button" variant="ghost" size="sm" className="font-bold text-red-600" onClick={() => void setEntryStatus([r], "dq")}>
                  DQ
                </Button>
                <Button type="button" variant="ghost" size="sm" onClick={() => void setEntryStatus([r], "nr")}>
                  NR
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-destructive"
                  onClick={() => setRemoving({ rows: [r], done: () => {}, force: false })}
                >
                  Remove
                </Button>
              </>
            ) : null}
          </div>
        );
      },
    });
  }

  return (
    <>
    {scoresFor && tournamentId && scoresFor.accountId ? (
      <PlayerScorecardDialog
        tournamentId={tournamentId}
        accountId={scoresFor.accountId}
        playerName={registrationName(scoresFor)}
        showHandicaps
        adminTheme
        onClose={() => setScoresFor(null)}
        onRemove={async (roundId, holeNumber) => {
          await removeScore.mutateAsync({ roundId, accountId: scoresFor.accountId as string, holeNumber });
          toast.success(`Hole ${holeNumber} score removed`);
        }}
      />
    ) : null}
    <AppDataTable<TournamentRegistration>
      data={registrations}
      columns={columns}
      isLoading={isLoading}
      emptyState={{ title: emptyMessage }}
      pagination={pagination}
      filters={filters}
      toolbar={toolbar}
      {...(onSearchQueryChange
        ? {
            search: {
              value: searchQuery ?? "",
              onChange: onSearchQueryChange,
              placeholder: "Search name, draw name, email, role…",
            },
          }
        : { localSearch: { placeholder: "Search name, email, role…" } })}
      pdf={{ title: "Registrations", subtitle: tournamentName }}
      selection={{
        getRowId: (r) => r.id,
        exportName,
        exportRow: (r) => exportRow(r, teamNameById),
        actions: !readOnly
          ? (rows, clear) => (
              <>
                {onSetStatus ? (
                  <>
                    <Button type="button" size="sm" variant="ghost" onClick={() => onSetStatus(rows, "confirmed", clear)}>
                      Confirm
                    </Button>
                    <Button type="button" size="sm" variant="ghost" onClick={() => onSetStatus(rows, "waitlisted", clear)}>
                      Waitlist
                    </Button>
                  </>
                ) : null}
                {canEdit ? (
                  <>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setRoleEdit({ rows, done: clear, roles: ["player"] })}
                    >
                      Edit role
                    </Button>
                    <Button type="button" size="sm" variant="ghost" className="font-bold text-red-600" onClick={() => { void setEntryStatus(rows, "dq"); clear(); }}>
                      DQ
                    </Button>
                    <Button type="button" size="sm" variant="ghost" onClick={() => { void setEntryStatus(rows, "nr"); clear(); }}>
                      NR
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="text-destructive"
                      onClick={() => setRemoving({ rows, done: clear, force: false })}
                    >
                      Remove
                    </Button>
                  </>
                ) : null}
              </>
            )
          : undefined,
      }}
    />

    <ConfirmShell
      open={Boolean(removing)}
      onOpenChange={(open) => !open && setRemoving(null)}
      title={removing?.force ? "Remove and delete scores?" : `Remove ${removing?.rows.length === 1 ? registrationName(removing.rows[0]) : `${removing?.rows.length ?? 0} people`}?`}
      description={
        removing?.note ??
        "They are taken out of the tournament entirely: registration, team seat and round lists. This is not a cancellation and can't be undone."
      }
      confirmLabel={removing?.force ? "Remove anyway" : "Remove"}
      tone="danger"
      busy={removeMutation.isPending}
      onConfirm={() => void runRemove()}
    />

    <ConfirmShell
      open={Boolean(roleEdit)}
      onOpenChange={(open) => !open && setRoleEdit(null)}
      title={roleEdit && roleEdit.rows.length === 1 ? `Edit role · ${registrationName(roleEdit.rows[0])}` : `Edit role · ${roleEdit?.rows.length ?? 0} people`}
      description="Pick every role they should have. A marshal or official can then be given holes to score."
      confirmLabel="Save role"
      busy={rolesMutation.isPending}
      confirmDisabled={!roleEdit || roleEdit.roles.length === 0}
      onConfirm={() => void runRoles()}
    >
      {ALL_ROLES.map((role) => (
        <label key={role} className="flex items-center gap-2 text-sm capitalize">
          <Checkbox
            checked={roleEdit?.roles.includes(role) ?? false}
            onCheckedChange={(on) =>
              setRoleEdit((prev) =>
                prev
                  ? { ...prev, roles: on ? [...prev.roles, role] : prev.roles.filter((x) => x !== role) }
                  : prev,
              )
            }
          />
          {role}
        </label>
      ))}
    </ConfirmShell>



    <ConfirmShell
      open={Boolean(detailsEdit)}
      onOpenChange={(open) => !open && setDetailsEdit(null)}
      title={detailsEdit ? `Edit · ${registrationName(detailsEdit.row)}` : "Edit player"}
      description="Change the player's name, handicaps and draw details. Category follows the playing handicap."
      confirmLabel="Save"
      busy={detailsMutation.isPending}
      onConfirm={() => void runDetails()}
    >
      {detailsEdit ? (
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">Name</span>
            <input className={EDIT_INPUT} value={detailsEdit.name}
              onChange={(e) => setDetailsEdit((p) => (p ? { ...p, name: e.target.value } : p))} autoFocus />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">Handicap index</span>
              <input className={EDIT_INPUT} type="number" inputMode="decimal" step="any" value={detailsEdit.index}
                onChange={(e) => setDetailsEdit((p) => (p ? { ...p, index: e.target.value } : p))} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">Playing handicap</span>
              <input className={EDIT_INPUT} type="number" inputMode="numeric" step="1" value={detailsEdit.playing}
                onChange={(e) => setDetailsEdit((p) => (p ? { ...p, playing: e.target.value } : p))} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">Tee time</span>
              <input className={EDIT_INPUT} value={detailsEdit.teeTime} placeholder="e.g. 6:00 AM"
                onChange={(e) => setDetailsEdit((p) => (p ? { ...p, teeTime: e.target.value } : p))} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">Position (1-4)</span>
              <input className={EDIT_INPUT} type="number" inputMode="numeric" step="1" min="1" max="4" value={detailsEdit.position}
                onChange={(e) => setDetailsEdit((p) => (p ? { ...p, position: e.target.value } : p))} />
            </label>
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm text-muted-foreground">Roles</span>
            <div className="flex flex-wrap gap-3">
              {ALL_ROLES.map((role) => (
                <label key={role} className="flex items-center gap-1.5 text-sm capitalize">
                  <Checkbox
                    checked={detailsEdit.roles.includes(role)}
                    onCheckedChange={(on) =>
                      setDetailsEdit((p) =>
                        p ? { ...p, roles: on ? [...p.roles, role] : p.roles.filter((x) => x !== role) } : p,
                      )
                    }
                  />
                  {role}
                </label>
              ))}
            </div>
          </div>
          {detailsEdit.roles.includes("marshal") || detailsEdit.roles.includes("official") ? (
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">Holes to score (e.g. 1, 2, 3 — blank = all holes)</span>
              <input className={EDIT_INPUT} value={detailsEdit.holes} placeholder="e.g. 4"
                onChange={(e) => setDetailsEdit((p) => (p ? { ...p, holes: e.target.value } : p))} />
            </label>
          ) : null}
        </div>
      ) : null}
    </ConfirmShell>
    </>
  );
}
