"use client";

import { useEffect, useMemo, useState } from "react";
import { Plus, ShieldCheck, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { AppFormDialog } from "@/components/ui/app-dialog";
import { AppTablePagination } from "@/components/ui/app-table";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { FilterMenu } from "@/components/ops/page-kit";
import { Button } from "@/components/ui/button";
import type {
  ScoringScope,
  TournamentRegistration,
  TournamentRound,
  TournamentScoreboardRow,
  TournamentTeam,
} from "@/api/schemas/tournament.schema";
import {
  useMyTournamentScoringPermissions,
  useSubmitTournamentRoundScores,
  useSubmitTournamentScoreEntry,
  useTournamentScoreboard,
  useTournamentScoreEvents,
  useUpdateRegistrationScoringPermissions,
} from "@/hooks/api/use-tournaments";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

type ScopeType = "none" | "tournament" | "team" | "player";
export type HoleSelection = "all" | "specific";

const DEFAULT_HOLES_PER_ROUND = 18;

/**
 * Shared control for the orthogonal per-hole scoring restriction.
 * "All holes" => no holeNumbers on the scope (whole field).
 * "Specific holes" => the selected hole numbers are attached to every scope.
 */
export function HoleSelector({
  selection,
  onSelectionChange,
  holeNumbers,
  onHoleNumbersChange,
  holesPerRound,
  disabled = false,
}: {
  selection: HoleSelection;
  onSelectionChange: (value: HoleSelection) => void;
  holeNumbers: number[];
  onHoleNumbersChange: (value: number[]) => void;
  holesPerRound?: number | null;
  disabled?: boolean;
}) {
  const holeCount = holesPerRound && holesPerRound > 0 ? holesPerRound : DEFAULT_HOLES_PER_ROUND;
  const holes = useMemo(
    () => Array.from({ length: holeCount }, (_, index) => index + 1),
    [holeCount],
  );
  const selected = useMemo(() => new Set(holeNumbers), [holeNumbers]);

  const toggleHole = (hole: number) => {
    const next = new Set(selected);
    if (next.has(hole)) {
      next.delete(hole);
    } else {
      next.add(hole);
    }
    onHoleNumbersChange(Array.from(next).sort((a, b) => a - b));
  };

  return (
    <div className="grid gap-3">
      <SelectField
        label="Holes"
        value={selection}
        onChange={(value) => onSelectionChange(value as HoleSelection)}
        disabled={disabled}
        options={[
          { label: "All holes", value: "all" },
          { label: "Specific holes", value: "specific" },
        ]}
      />
      {selection === "specific" ? (
        <div className="grid gap-2">
          <div className="flex flex-wrap gap-1.5">
            {holes.map((hole) => {
              const isActive = selected.has(hole);
              return (
                <Button
                  key={`hole-${hole}`}
                  type="button"
                  variant={isActive ? "default" : "outline"}
                  size="sm"
                  disabled={disabled}
                  className="h-9 w-9 rounded-lg px-0 text-xs"
                  aria-pressed={isActive}
                  title={`Hole ${hole}`}
                  onClick={() => toggleHole(hole)}
                >
                  {hole}
                </Button>
              );
            })}
          </div>
          <p className="text-[11px] text-muted-foreground">
            {selected.size
              ? `Scoring limited to ${selected.size} hole${selected.size === 1 ? "" : "s"}.`
              : "Select at least one hole, or switch to All holes."}
          </p>
        </div>
      ) : null}
    </div>
  );
}

type ScoringPermissionsDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tournamentId?: string;
  registration: TournamentRegistration | null;
  registrations: TournamentRegistration[];
  teams: TournamentTeam[];
  holesPerRound?: number | null;
};

export function ScoringPermissionsDialog({
  open,
  onOpenChange,
  tournamentId,
  registration,
  registrations,
  teams,
  holesPerRound,
}: ScoringPermissionsDialogProps) {
  if (!open || !registration?.id) return null;
  return (
    <ScoringPermissionsDialogInner
      key={registration.id}
      open={open}
      onOpenChange={onOpenChange}
      tournamentId={tournamentId}
      registration={registration}
      registrations={registrations}
      teams={teams}
      holesPerRound={holesPerRound}
    />
  );
}

function ScoringPermissionsDialogInner({
  open,
  onOpenChange,
  tournamentId,
  registration,
  registrations,
  teams,
  holesPerRound,
}: Omit<ScoringPermissionsDialogProps, "registration"> & { registration: TournamentRegistration }) {
  const derivedScopeState = useMemo(() => {
    // Existing scopes may arrive camelCase (schema-parsed) or snake_case (raw
    // API); normalise both before deriving the editor state.
    const scopesRaw = (registration?.scoringScopes ??
      registration?.scoring_scopes ??
      (registration as { scopes?: unknown[] } | undefined)?.scopes ??
      []) as Array<Record<string, unknown>>;
    const scopes = scopesRaw
      .filter((scope) => scope && (scope.isActive ?? scope.is_active) !== false)
      .map((scope) => ({
        scopeType: (scope.scopeType ?? scope.scope_type) as ScopeType | undefined,
        teamId: (scope.teamId ?? scope.team_id ?? "") as string,
        playerAccountId: (scope.playerAccountId ?? scope.player_account_id ?? "") as string,
        holeNumbers: (scope.holeNumbers ?? scope.hole_numbers ?? []) as number[],
      }));
    // Union of hole numbers across active scopes; empty => whole field.
    const holeNumbers = Array.from(
      new Set(scopes.flatMap((scope) => scope.holeNumbers ?? [])),
    ).sort((a, b) => a - b);
    const holeSelection: HoleSelection = holeNumbers.length ? "specific" : "all";

    if (!scopes.length) {
      return {
        scopeType: "tournament" as ScopeType,
        teamIds: [] as string[],
        playerAccountId: "",
        holeSelection,
        holeNumbers,
      };
    }

    const teamIds = Array.from(
      new Set(
        scopes
          .filter((scope) => scope.scopeType === "team")
          .map((scope) => scope.teamId ?? "")
          .filter(Boolean),
      ),
    );
    if (teamIds.length) {
      return { scopeType: "team" as ScopeType, teamIds, playerAccountId: "", holeSelection, holeNumbers };
    }

    const firstPlayer = scopes.find((scope) => scope.scopeType === "player");
    if (firstPlayer?.playerAccountId) {
      return {
        scopeType: "player" as ScopeType,
        teamIds: [] as string[],
        playerAccountId: firstPlayer.playerAccountId,
        holeSelection,
        holeNumbers,
      };
    }

    return {
      scopeType: "tournament" as ScopeType,
      teamIds: [] as string[],
      playerAccountId: "",
      holeSelection,
      holeNumbers,
    };
  }, [registration]);

  const [scopeType, setScopeType] = useState<ScopeType>(() => derivedScopeState.scopeType);
  const [teamIds, setTeamIds] = useState<string[]>(() => derivedScopeState.teamIds);
  const [playerAccountId, setPlayerAccountId] = useState(() => derivedScopeState.playerAccountId);
  const [holeSelection, setHoleSelection] = useState<HoleSelection>(() => derivedScopeState.holeSelection);
  const [holeNumbers, setHoleNumbers] = useState<number[]>(() => derivedScopeState.holeNumbers);
  // The registration's scopes can arrive after this dialog mounts (background
  // refetch), so re-seed the editor whenever the derived state changes.
  useEffect(() => {
    setScopeType(derivedScopeState.scopeType);
    setTeamIds(derivedScopeState.teamIds);
    setPlayerAccountId(derivedScopeState.playerAccountId);
    setHoleSelection(derivedScopeState.holeSelection);
    setHoleNumbers(derivedScopeState.holeNumbers);
  }, [derivedScopeState]);
  const mutation = useUpdateRegistrationScoringPermissions();
  const playerOptions = useMemo(() => confirmedPlayerOptions(registrations), [registrations]);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const scopes = buildScopes({
      scopeType,
      teamIds,
      playerAccountId,
      holeNumbers: holeSelection === "specific" ? holeNumbers : undefined,
    });
    if (scopeType !== "none" && !scopes.length) {
      toast.error("Select a scoring scope.");
      return;
    }
    if (scopeType !== "none" && holeSelection === "specific" && !holeNumbers.length) {
      toast.error("Select at least one hole, or choose All holes.");
      return;
    }

    mutation.mutate(
      {
        registrationId: registration.id,
        tournamentId,
        payload: { scopes },
      },
      {
        onSuccess: () => {
          toast.success("Scoring permissions updated");
          onOpenChange(false);
        },
        onError: (error) => toast.error(getErrorMessage(error, "Unable to update scoring permissions")),
      },
    );
  };

  const displayName = registrationDisplayName(registration);

  return (
    <AppFormDialog
      as="sheet"
      open={open}
      onOpenChange={onOpenChange}
      title="Scoring permissions"
      description={displayName}
      onSubmit={handleSubmit}
      submitLabel="Save permissions"
      isSubmitting={mutation.isPending}
      icon={<ShieldCheck className="h-5 w-5" />}
    >
      <ScopeEditor
        scopeType={scopeType}
        onScopeTypeChange={setScopeType}
        teamIds={teamIds}
        onTeamIdsChange={setTeamIds}
        playerAccountId={playerAccountId}
        onPlayerAccountIdChange={setPlayerAccountId}
        teams={teams}
        playerOptions={playerOptions}
        holeSelection={holeSelection}
        onHoleSelectionChange={setHoleSelection}
        holeNumbers={holeNumbers}
        onHoleNumbersChange={setHoleNumbers}
        holesPerRound={holesPerRound}
      />
    </AppFormDialog>
  );
}

type MarshalModePanelProps = {
  tournamentId?: string;
  rounds: TournamentRound[];
  registrations: TournamentRegistration[];
  canManage: boolean;
};

type TournamentScoreEntryPanelProps = {
  tournamentId?: string;
  rounds: TournamentRound[];
  registrations: TournamentRegistration[];
  canManage: boolean;
};

function TournamentScoreEntryPanel({
  tournamentId,
  rounds,
  registrations,
  canManage,
}: TournamentScoreEntryPanelProps) {
  const adminScoreMutation = useSubmitTournamentRoundScores();
  const scopedScoreMutation = useSubmitTournamentScoreEntry();

  const [mode, setMode] = useState<"scoped" | "admin">(canManage ? "admin" : "scoped");
  const [roundId, setRoundId] = useState("");
  const [accountId, setAccountId] = useState("");
  const [holeNumber, setHoleNumber] = useState("");
  const [strokes, setStrokes] = useState("");
  const [expectedScoreVersion, setExpectedScoreVersion] = useState("");
  const [reason, setReason] = useState("");
  const [overrideLock, setOverrideLock] = useState(false);

  const playerOptions = useMemo(
    () => confirmedPlayerOptions(registrations),
    [registrations],
  );

  const handleSubmitScore = () => {
    if (!tournamentId || !roundId || !accountId || !holeNumber || !strokes) {
      toast.error("Round, player, hole, and strokes are required.");
      return;
    }

    const parsedHole = Number.parseInt(holeNumber, 10);
    const parsedStrokes = Number.parseInt(strokes, 10);
    if (
      !Number.isFinite(parsedHole) ||
      parsedHole < 1 ||
      !Number.isFinite(parsedStrokes) ||
      parsedStrokes < 0
    ) {
      toast.error("Enter valid scoring values.");
      return;
    }

    const version = expectedScoreVersion
      ? Number.parseInt(expectedScoreVersion, 10)
      : undefined;
    const payload = {
      overrideLock: canManage && overrideLock,
      scores: [
        {
          accountId,
          holeNumber: parsedHole,
          strokes: parsedStrokes,
          expectedScoreVersion: version,
          reason: reason.trim() || undefined,
        },
      ],
    };

    const mutation = mode === "admin" ? adminScoreMutation : scopedScoreMutation;
    mutation.mutate(
      { tournamentId, roundId, payload },
      {
        onSuccess: () => {
          toast.success("Tournament score recorded");
          setHoleNumber("");
          setStrokes("");
          setExpectedScoreVersion("");
          setReason("");
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to record tournament score")),
      },
    );
  };

  const isSubmitting = adminScoreMutation.isPending || scopedScoreMutation.isPending;

  return (
    <section className="rounded-lg border border-border bg-card p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Record a score</h3>
        {canManage ? (
          <FilterMenu label="Entry mode" value={mode} onChange={(value) => setMode(value === "admin" ? "admin" : "scoped")} options={[
            { label: "Assigned scoring", value: "scoped" },
            { label: "Tournament administrator", value: "admin" },
          ]} />
        ) : null}
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <SelectField
          label="Round"
          value={roundId}
          onChange={setRoundId}
          placeholder="Select round"
          options={rounds
            .filter((round) => Boolean(round.id))
            .map((round) => ({
              value: round.id ?? "",
              label: `${round.roundNumber ?? round.round_number ?? "Round"} - ${
                round.name ??
                round.roundName ??
                round.round_name ??
                `Round ${round.roundNumber ?? round.round_number ?? ""}`
              }`,
            }))}
        />
        <SelectField
          label="Player"
          value={accountId}
          onChange={setAccountId}
          placeholder="Select player"
          options={playerOptions}
        />
        <FormField
          label="Hole"
          type="number"
          value={holeNumber}
          onChange={setHoleNumber}
        />
        <FormField
          label="Strokes"
          type="number"
          value={strokes}
          onChange={setStrokes}
        />
      </div>
      <details className="mt-3 rounded-md border border-border px-3 py-2">
        <summary className="cursor-pointer text-sm font-medium">Correction options</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <FormField label="Expected version" type="number" value={expectedScoreVersion} onChange={setExpectedScoreVersion} />
          <FormField label="Reason" value={reason} onChange={setReason} placeholder="Reason for the correction" />
        </div>
        {canManage && mode === "scoped" ? (
          <label className="mt-3 flex items-center gap-2 text-sm">
            <Checkbox checked={overrideLock} onCheckedChange={(checked) => setOverrideLock(checked === true)} />
            Override scoring lock
          </label>
        ) : null}
      </details>
      <Button
        type="button"
        className="mt-4 w-full rounded-md bg-foreground text-white hover:bg-primary"
        disabled={isSubmitting}
        onClick={handleSubmitScore}
      >
        {isSubmitting ? "Recording..." : "Record tournament score"}
      </Button>
    </section>
  );
}

export function MarshalModePanel({
  tournamentId,
  rounds,
  registrations,
  canManage,
}: MarshalModePanelProps) {
  const scoreboardQuery = useTournamentScoreboard(tournamentId);
  const [auditOpen, setAuditOpen] = useState(false);
  const scoreEventsQuery = useTournamentScoreEvents(auditOpen ? tournamentId : undefined, { since_seq: 0, limit: 100 });
  const permissionsQuery = useMyTournamentScoringPermissions(tournamentId);
  const [scoreboardPage, setScoreboardPage] = useState(1);
  const [scoreboardPageSize, setScoreboardPageSize] = useState(8);
  const [eventPage, setEventPage] = useState(1);
  const [eventPageSize, setEventPageSize] = useState(5);

  const scoreboardRows = scoreboardQuery.data ?? [];
  const eventRows = scoreEventsQuery.data ?? [];
  const scoreStart = (scoreboardPage - 1) * scoreboardPageSize;
  const visibleScoreboard = scoreboardRows.slice(scoreStart, scoreStart + scoreboardPageSize);
  const eventStart = (eventPage - 1) * eventPageSize;
  const visibleEvents = eventRows.slice(eventStart, eventStart + eventPageSize);

  return (
    <div className="space-y-5">
      {rounds.length > 0 && (canManage || Boolean(permissionsQuery.data?.length)) ? (
        <TournamentScoreEntryPanel tournamentId={tournamentId} rounds={rounds} registrations={registrations} canManage={canManage} />
      ) : null}

      <h3 className="text-sm font-semibold">Standings</h3>
      <ScoreboardTable
        rows={visibleScoreboard}
        isLoading={scoreboardQuery.isLoading}
      />
      <AppTablePagination
        page={scoreboardPage}
        pageSize={scoreboardPageSize}
        total={scoreboardRows.length}
        onPageChange={setScoreboardPage}
        onPageSizeChange={(size) => {
          setScoreboardPageSize(size);
          setScoreboardPage(1);
        }}
        pageSizeOptions={[5, 8, 12, 24]}
        showPageSizeControl
        label="Players"
      />

      <details className="rounded-lg border border-border bg-card p-4" onToggle={(event) => setAuditOpen(event.currentTarget.open)}>
        <summary className="mb-2 cursor-pointer text-sm font-semibold">Score history</summary>
        {scoreEventsQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading score events...</p>
        ) : visibleEvents.length === 0 ? (
          <p className="text-sm text-muted-foreground">No score changes recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {visibleEvents.map((event, index) => (
              <div
                key={`${event.seq ?? index}-${event.createdAt ?? index}`}
                className="rounded-xl border border-border bg-muted px-3 py-2 text-xs text-foreground"
              >
                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold">{event.eventType ?? "score_event"}</span>
                  <span className="text-muted-foreground">Seq {event.seq ?? "—"}</span>
                </div>
                <p className="mt-1 text-muted-foreground">
                  Round {event.roundId ?? "—"} • Player {event.accountId ?? "—"}
                </p>
              </div>
            ))}
          </div>
        )}
        <AppTablePagination
          page={eventPage}
          pageSize={eventPageSize}
          total={eventRows.length}
          onPageChange={setEventPage}
          onPageSizeChange={(size) => {
            setEventPageSize(size);
            setEventPage(1);
          }}
          pageSizeOptions={[5, 10, 25, 50]}
          showPageSizeControl
          label="Events"
        />
      </details>
    </div>
  );
}

function ScopeEditor({
  scopeType,
  onScopeTypeChange,
  teamIds,
  onTeamIdsChange,
  playerAccountId,
  onPlayerAccountIdChange,
  teams,
  playerOptions,
  holeSelection,
  onHoleSelectionChange,
  holeNumbers,
  onHoleNumbersChange,
  holesPerRound,
  disabled = false,
}: {
  scopeType: ScopeType;
  onScopeTypeChange: (value: ScopeType) => void;
  teamIds: string[];
  onTeamIdsChange: (value: string[]) => void;
  playerAccountId: string;
  onPlayerAccountIdChange: (value: string) => void;
  teams: TournamentTeam[];
  playerOptions: Array<{ label: string; value: string }>;
  holeSelection: HoleSelection;
  onHoleSelectionChange: (value: HoleSelection) => void;
  holeNumbers: number[];
  onHoleNumbersChange: (value: number[]) => void;
  holesPerRound?: number | null;
  disabled?: boolean;
}) {
  const teamOptions = useMemo(
    () =>
      teams
        .filter((team) => Boolean(team.id))
        .map((team) => ({
          value: team.id ?? "",
          label: team.teamName ?? team.id ?? "Team",
        })),
    [teams],
  );

  const ensureTeamRows = (value: string[]) => {
    if (value.length > 0) return value;
    return [""];
  };

  return (
    <section className={cn("rounded-xl border border-border bg-card p-4", disabled && "opacity-60")}>
      <p className="text-xs font-semibold text-muted-foreground">Scoring scope</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <SelectField
          label="Scope"
          value={scopeType}
          onChange={(value) => onScopeTypeChange(value as ScopeType)}
          disabled={disabled}
          options={[
            { label: "None", value: "none" },
            { label: "Tournament", value: "tournament" },
            { label: "Team", value: "team" },
            { label: "Player", value: "player" },
          ]}
        />
        {scopeType === "team" ? (
          <div className="md:col-span-2">
            <div className="flex items-center justify-between gap-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-8 gap-1 rounded-md px-3 text-[11px]"
                disabled={disabled}
                onClick={() => onTeamIdsChange([...ensureTeamRows(teamIds), ""])}
              >
                <Plus className="h-3.5 w-3.5" />
                Add team
              </Button>
            </div>
            <div className="mt-2 grid gap-2">
              {ensureTeamRows(teamIds).map((value, index) => (
                <div key={`team-scope-${index}`} className="grid grid-cols-[1fr_auto] gap-2">
                  <SelectField
                    label={index === 0 ? "Team" : `Team ${index + 1}`}
                    value={value}
                    onChange={(nextValue) => {
                      const next = [...ensureTeamRows(teamIds)];
                      next[index] = nextValue;
                      onTeamIdsChange(next);
                    }}
                    disabled={disabled}
                    placeholder="Select team"
                    options={teamOptions}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="mt-7 h-10 w-10 rounded-xl"
                    disabled={disabled}
                    onClick={() => {
                      const next = [...ensureTeamRows(teamIds)];
                      if (next.length === 1) {
                        next[0] = "";
                        onTeamIdsChange(next);
                        return;
                      }
                      next.splice(index, 1);
                      onTeamIdsChange(next);
                    }}
                    title="Remove team scope"
                    aria-label="Remove team scope"
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              ))}
            </div>
          </div>
        ) : null}
        {scopeType === "player" ? (
          <SelectField
            label="Player"
            value={playerAccountId}
            onChange={onPlayerAccountIdChange}
            disabled={disabled}
            placeholder="Select player"
            options={playerOptions}
          />
        ) : null}
        {scopeType !== "none" ? (
          <div className="md:col-span-2">
            <HoleSelector
              selection={holeSelection}
              onSelectionChange={onHoleSelectionChange}
              holeNumbers={holeNumbers}
              onHoleNumbersChange={onHoleNumbersChange}
              holesPerRound={holesPerRound}
              disabled={disabled}
            />
          </div>
        ) : null}
      </div>
    </section>
  );
}

function ScoreboardTable({
  rows,
  isLoading,
}: {
  rows: TournamentScoreboardRow[];
  isLoading: boolean;
}) {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading scoreboard...</p>;
  }
  if (!rows.length) {
    return <p className="text-sm text-muted-foreground">No scores recorded yet.</p>;
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <table className="w-full text-left text-xs text-foreground">
        <thead className="bg-muted uppercase text-muted-foreground">
          <tr>
            <th className="px-3 py-2">Pos</th>
            <th className="px-3 py-2">Player</th>
            <th className="px-3 py-2 text-right">To par</th>
            <th className="px-3 py-2 text-right">Today</th>
            <th className="px-3 py-2 text-right">Thru</th>
            <th className="px-3 py-2 text-right">Total</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.accountId ?? index}-${row.position ?? index}`} className="border-t border-border">
              <td className="px-3 py-2 font-semibold">{row.positionLabel ?? row.position ?? "—"}</td>
              <td className="px-3 py-2">{scoreboardPlayerName(row)}</td>
              <td className="px-3 py-2 text-right">{row.toParLabel ?? formatSigned(row.toPar)}</td>
              <td className="px-3 py-2 text-right">{row.todayLabel ?? formatSigned(row.today)}</td>
              <td className="px-3 py-2 text-right">{row.thru ?? "—"}</td>
              <td className="px-3 py-2 text-right">{row.totalStrokes ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SelectField({
  label,
  value,
  onChange,
  options,
  placeholder = "Select",
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ label: string; value: string }>;
  placeholder?: string;
  disabled?: boolean;
}) {
  return (
    <label className="grid gap-2">
      <span className="text-xs font-semibold text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={onChange} disabled={disabled}>
        <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground">
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent className="max-h-64 rounded-lg border border-primary/15 bg-card text-sm text-foreground">
          {options.length ? (
            options.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))
          ) : (
            <div className="px-3 py-2 text-xs text-muted-foreground">No options available</div>
          )}
        </SelectContent>
      </Select>
    </label>
  );
}

function FormField({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: React.HTMLInputTypeAttribute;
  placeholder?: string;
}) {
  return (
    <label className="grid gap-2">
      <span className="text-xs font-semibold text-muted-foreground">{label}</span>
      <Input
        value={value}
        type={type}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        className="rounded-xl border-primary/15 bg-card text-sm text-foreground"
      />
    </label>
  );
}

function buildScopes(input: {
  scopeType: ScopeType;
  teamIds?: string[];
  playerAccountId?: string;
  holeNumbers?: number[];
}): ScoringScope[] {
  if (input.scopeType === "none") return [];
  // Empty/omitted holeNumbers means ALL holes (whole field).
  const holeNumbers = normalizeHoleNumbers(input.holeNumbers);
  if (input.scopeType === "team") {
    const teamIds = Array.from(new Set((input.teamIds ?? []).map((id) => id.trim()).filter(Boolean)));
    if (!teamIds.length) return [];
    return teamIds.map((teamId) => ({ scopeType: "team", teamId, playerAccountId: undefined, holeNumbers }));
  }
  if (input.scopeType === "player") {
    if (!input.playerAccountId) return [];
    return [{ scopeType: "player", teamId: undefined, playerAccountId: input.playerAccountId, holeNumbers }];
  }
  return [{ scopeType: "tournament", teamId: undefined, playerAccountId: undefined, holeNumbers }];
}

function normalizeHoleNumbers(holeNumbers?: number[]): number[] | undefined {
  if (!holeNumbers?.length) return undefined;
  return Array.from(new Set(holeNumbers)).sort((a, b) => a - b);
}

function confirmedPlayerOptions(registrations: TournamentRegistration[]) {
  return registrations
    .filter((registration) => (registration.status ?? "pending") === "confirmed")
    .map((registration) => {
      const accountId = registration.accountId ?? registration.account_id ?? "";
      if (!accountId) return null;
      return {
        value: accountId,
        label: registrationDisplayName(registration),
      };
    })
    .filter((option): option is { value: string; label: string } => Boolean(option));
}

function registrationDisplayName(registration: TournamentRegistration) {
  const fullName = [registration.firstName, registration.lastName].filter(Boolean).join(" ").trim();
  return (
    fullName ||
    registration.username ||
    registration.email ||
    registration.tybid ||
    registration.registrationNumber ||
    registration.accountId ||
    registration.account_id ||
    "Participant"
  );
}

function scoreboardPlayerName(row: TournamentScoreboardRow) {
  const fullName = [row.firstName, row.lastName].filter(Boolean).join(" ").trim();
  return fullName || row.username || row.accountId || "Player";
}

function formatSigned(value?: number | null) {
  if (typeof value !== "number") return "—";
  if (value > 0) return `+${value}`;
  if (value === 0) return "E";
  return String(value);
}
