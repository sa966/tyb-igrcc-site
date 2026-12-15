"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ChevronDown, UserPlus } from "lucide-react";
import { toast } from "sonner";

import type { Account } from "@/api/schemas/accounts.schema";
import type {
  ScoringScope,
  TournamentParticipantInput,
  TournamentRegistration,
  TournamentTeam,
} from "@/api/schemas/tournament.schema";
import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownLabel,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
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
import { useAccounts } from "@/hooks/api/use-accounts";
import {
  useAddTournamentParticipants,
  useTournament,
  useTournamentRegistrations,
  useTournamentTeams,
  useUpdateRegistrationStatus,
} from "@/hooks/api/use-tournaments";
import {
  RegistrationsTable,
  exportRegistrationsCsv,
  exportRegistrationsPdf,
  registrationMatchesQuery,
} from "@/features/tournaments/components/registrations-table";
import { tournamentLogoUrls } from "@/lib/export-pdf";
import { RegistrationsExportMenu } from "@/features/tournaments/components/registrations-export-menu";
import { ScoringPermissionsDialog } from "@/features/tournaments/components/tournament-workflow-panels";
import { HoleSelector, type HoleSelection } from "@/features/tournaments/components/tournament-workflow-panels";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

type ParticipantRole = "player" | "marshal" | "official" | "spectator";
type ScopeType = "none" | "tournament" | "team" | "player";
type ParticipantSource = "account" | "tybid" | "email" | "guest";

type GuestFormEntry = {
  email: string;
  phoneNumber: string;
  firstName: string;
  lastName: string;
  handicap: string;
};

type ParticipantFormState = {
  approve: boolean;
  source: ParticipantSource;
  registrationRole: ParticipantRole;
  approvalNote: string;
  scopeType: ScopeType;
  teamId: string;
  playerAccountId: string;
  holeSelection: HoleSelection;
  holeNumbers: number[];
  accountSearch: string;
  selectedAccountIds: string[];
  bulkTybid: string;
  bulkEmail: string;
  guests: GuestFormEntry[];
};

const INITIAL_FORM: ParticipantFormState = {
  approve: true,
  source: "account",
  registrationRole: "player",
  approvalNote: "",
  scopeType: "none",
  teamId: "",
  playerAccountId: "",
  holeSelection: "all",
  holeNumbers: [],
  accountSearch: "",
  selectedAccountIds: [],
  bulkTybid: "",
  bulkEmail: "",
  guests: [
    {
      email: "",
      phoneNumber: "",
      firstName: "",
      lastName: "",
      handicap: "",
    },
  ],
};

export function TournamentParticipantOnboardingPageClient({
  tournamentId,
}: {
  tournamentId: string;
}) {
  const [form, setForm] = useState<ParticipantFormState>(INITIAL_FORM);
  const [accountDropdownOpen, setAccountDropdownOpen] = useState(false);

  const registrationsQuery = useTournamentRegistrations(tournamentId);
  const teamsQuery = useTournamentTeams(tournamentId);
  const tournamentQuery = useTournament(tournamentId);
  const mutation = useAddTournamentParticipants();
  const statusMutation = useUpdateRegistrationStatus();
  const [permissionsRegistration, setPermissionsRegistration] = useState<TournamentRegistration | null>(null);
  const [participantsPage, setParticipantsPage] = useState(1);
  const [participantsQuery, setParticipantsQuery] = useState("");
  const [participantsPageSize, setParticipantsPageSize] = useState(25);

  const registrations = useMemo(
    () => registrationsQuery.data ?? [],
    [registrationsQuery.data],
  );
  // The table searches the whole list; paging happens after the search.
  const visibleRegistrations = useMemo(
    () => (participantsQuery.trim() ? registrations.filter((r) => registrationMatchesQuery(r, participantsQuery)) : registrations),
    [registrations, participantsQuery],
  );
  const teams = useMemo(() => teamsQuery.data ?? [], [teamsQuery.data]);

  const accountsQuery = useAccounts({
    page: 1,
    pageSize: 200,
    search: form.accountSearch.trim() || undefined,
    isActive: true,
  });

  const confirmedPlayers = useMemo(
    () => confirmedPlayerOptions(registrations),
    [registrations],
  );

  const accountOptions = useMemo(
    () => accountsQuery.data?.items ?? [],
    [accountsQuery.data?.items],
  );

  const selectedAccountSet = useMemo(
    () => new Set(form.selectedAccountIds),
    [form.selectedAccountIds],
  );

  const selectedAccountLabels = useMemo(() => {
    if (!form.selectedAccountIds.length) return [];
    const index = new Map(accountOptions.map((acct) => [acct.id, acct]));
    return form.selectedAccountIds.map((accountId) => {
      const account = index.get(accountId);
      return account ? accountLabel(account) : accountId;
    });
  }, [accountOptions, form.selectedAccountIds]);

  const scopes = useMemo(() => buildScopes(form), [form]);
  const showScopes = form.registrationRole === "marshal" || form.registrationRole === "official";

  const payloadPreview = useMemo(() => {
    if (form.source === "account") return { count: form.selectedAccountIds.length };
    if (form.source === "email") return { count: parseBulkLines(form.bulkEmail).length };
    if (form.source === "tybid") return { count: parseBulkLines(form.bulkTybid).length };
    return { count: form.guests.filter((guest) => guest.firstName.trim()).length };
  }, [form.bulkEmail, form.bulkTybid, form.guests, form.selectedAccountIds.length, form.source]);

  const submitDisabled =
    mutation.isPending ||
    (form.source === "account" && form.selectedAccountIds.length === 0) ||
    (form.source === "email" && parseBulkLines(form.bulkEmail).length === 0) ||
    (form.source === "tybid" && parseBulkLines(form.bulkTybid).length === 0) ||
    (form.source === "guest" && form.guests.filter((guest) => guest.firstName.trim()).length === 0);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const participants = buildParticipants({
      form,
      scopes: showScopes ? scopes : [],
    });

    if (participants.length === 0) {
      toast.error("Add at least one participant.");
      return;
    }

    mutation.mutate(
      {
        tournamentId,
        payload: { approve: form.approve, participants },
      },
      {
        onSuccess: () => {
          toast.success(
            participants.length === 1
              ? "Participant onboarded"
              : `${participants.length} participants onboarded`,
          );
          setForm(INITIAL_FORM);
          setAccountDropdownOpen(false);
        },
        onError: (error) =>
          toast.error(getErrorMessage(error, "Unable to onboard participant(s)")),
      },
    );
  };

  return (
    <div className="mx-auto w-full max-w-5xl space-y-4 px-3 pb-12 pt-6 md:px-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold text-muted-foreground">
            Tournament participants
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-foreground">
            Onboard participants
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Add players, guests, marshals or officials to this tournament.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline">
            <Link href={`/tournaments/${tournamentId}?tab=entries`}>Back to entries</Link>
          </Button>
        </div>
      </header>

      <form
        onSubmit={handleSubmit}
        className="rounded-lg border border-border bg-card p-4"
      >
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-muted-foreground">
                Participant source
              </span>
              <Select
                value={form.source}
                onValueChange={(value) =>
                  setForm((prev) => ({
                    ...prev,
                    source: value as ParticipantSource,
                    selectedAccountIds: [],
                    bulkEmail: "",
                    bulkTybid: "",
                  }))
                }
              >
                <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
                  <SelectValue placeholder="Select source" />
                </SelectTrigger>
                <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
                  <SelectItem value="account">Existing accounts</SelectItem>
                  <SelectItem value="email">Email (bulk)</SelectItem>
                  <SelectItem value="tybid">Membership ID (bulk)</SelectItem>
                  <SelectItem value="guest">Guest</SelectItem>
                </SelectContent>
              </Select>
            </label>

            <label className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-muted-foreground">
                Role
              </span>
              <Select
                value={form.registrationRole}
                onValueChange={(value) =>
                  setForm((prev) => ({
                    ...prev,
                    registrationRole: value as ParticipantRole,
                    scopeType: "none",
                    teamId: "",
                    playerAccountId: "",
                    holeSelection: "all",
                    holeNumbers: [],
                  }))
                }
              >
                <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
                  <SelectValue placeholder="Select role" />
                </SelectTrigger>
                <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
                  <SelectItem value="player">Player</SelectItem>
                  <SelectItem value="marshal">Marshal</SelectItem>
                  <SelectItem value="official">Official</SelectItem>
                  <SelectItem value="spectator">Spectator</SelectItem>
                </SelectContent>
              </Select>
            </label>
          </div>

          <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3 text-sm text-foreground md:min-w-[20rem]">
            <div className="flex flex-col">
              <span className="text-xs font-semibold text-muted-foreground">
                Add now
              </span>
              <span className="text-sm font-semibold text-foreground">
                {payloadPreview.count || 0} participant{payloadPreview.count === 1 ? "" : "s"}
              </span>
            </div>
            <label className="flex items-center gap-3">
              <Checkbox
                checked={form.approve}
                onCheckedChange={(checked) =>
                  setForm((prev) => ({ ...prev, approve: checked === true }))
                }
              />
              <span className="text-xs font-semibold text-muted-foreground">
                Confirm immediately
              </span>
            </label>
          </div>
        </div>

        <div className="mt-4 space-y-4">
          {form.source === "account" ? (
            <section className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted-foreground">
                Accounts
              </p>

              <div className="mt-3 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <AppDropdown open={accountDropdownOpen} onOpenChange={setAccountDropdownOpen}>
                  <AppDropdownTrigger asChild>
                    <Button type="button" variant="outline" className="justify-between gap-2">
                      <span className="truncate">
                        {form.selectedAccountIds.length
                          ? `${form.selectedAccountIds.length} selected`
                          : "Select account(s)"}
                      </span>
                      <ChevronDown className="h-4 w-4 opacity-70" />
                    </Button>
                  </AppDropdownTrigger>
                  <AppDropdownContent className="w-[22rem]" align="start">
                    <AppDropdownLabel>Search accounts</AppDropdownLabel>
                    <div className="px-4 pb-3">
                      <Input
                        value={form.accountSearch}
                        onChange={(event) =>
                          setForm((prev) => ({
                            ...prev,
                            accountSearch: event.target.value,
                          }))
                        }
                        placeholder="Name, email, or username"
                      />
                    </div>
                    <AppDropdownSeparator />
                    <div className="max-h-96 overflow-auto px-2 pb-2">
                      {accountsQuery.isLoading ? (
                        <div className="px-2 py-2 text-xs text-muted-foreground">Loading…</div>
                      ) : accountOptions.length === 0 ? (
                        <div className="px-2 py-2 text-xs text-muted-foreground">
                          No accounts found.
                        </div>
                      ) : (
                        <div className="space-y-1">
                          {accountOptions.map((account) => {
                            const checked = selectedAccountSet.has(account.id);
                            return (
                              <button
                                key={account.id}
                                type="button"
                                onClick={() =>
                                  setForm((prev) => ({
                                    ...prev,
                                    selectedAccountIds: checked
                                      ? prev.selectedAccountIds.filter((id) => id !== account.id)
                                      : [...prev.selectedAccountIds, account.id],
                                  }))
                                }
                                className={cn(
                                  "flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm transition",
                                  checked
                                    ? "bg-muted text-foreground"
                                    : "hover:bg-muted text-muted-foreground",
                                )}
                              >
                                <span className="min-w-0 truncate">{accountLabel(account)}</span>
                                <Checkbox checked={checked} className="pointer-events-none" />
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                    <AppDropdownSeparator />
                    <div className="flex items-center justify-between gap-2 px-4 pt-1">
                      <div className="text-xs text-muted-foreground">
                        {form.selectedAccountIds.length} selected
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={() =>
                          setForm((prev) => ({ ...prev, selectedAccountIds: [] }))
                        }
                        disabled={form.selectedAccountIds.length === 0}
                      >
                        Clear
                      </Button>
                    </div>
                  </AppDropdownContent>
                </AppDropdown>

                {selectedAccountLabels.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedAccountLabels.slice(0, 3).map((label) => (
                      <span
                        key={label}
                        className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs text-foreground"
                      >
                        <span className="max-w-[16rem] truncate">{label}</span>
                      </span>
                    ))}
                    {selectedAccountLabels.length > 3 ? (
                      <span className="text-xs text-muted-foreground">
                        +{selectedAccountLabels.length - 3} more
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </section>
          ) : null}

          {form.source === "email" ? (
            <section className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted-foreground">
                Emails (one per line)
              </p>
              <textarea
                value={form.bulkEmail}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, bulkEmail: event.target.value }))
                }
                rows={6}
                placeholder="person1@example.com&#10;person2@example.com"
                className="mt-3 w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <p className="mt-2 text-xs text-muted-foreground">
                Parsed: {parseBulkLines(form.bulkEmail).length}
              </p>
            </section>
          ) : null}

          {form.source === "tybid" ? (
            <section className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted-foreground">
                TYBIDs (one per line)
              </p>
              <textarea
                value={form.bulkTybid}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, bulkTybid: event.target.value }))
                }
                rows={6}
                placeholder="JO/001&#10;JO/002"
                className="mt-3 w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <p className="mt-2 text-xs text-muted-foreground">
                Parsed: {parseBulkLines(form.bulkTybid).length}
              </p>
            </section>
          ) : null}

          {form.source === "guest" ? (
            <section className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs font-semibold text-muted-foreground">Guest</p>
              <div className="mt-3 space-y-3">
                {form.guests.map((guest, index) => (
                  <div
                    key={`guest-${index}`}
                    className="rounded-xl border border-border bg-card p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-muted-foreground">
                        Guest {index + 1}
                      </p>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-8 rounded-md px-3 text-[11px]"
                        onClick={() =>
                          setForm((prev) => ({
                            ...prev,
                            guests:
                              prev.guests.length <= 1
                                ? [
                                    {
                                      email: "",
                                      phoneNumber: "",
                                      firstName: "",
                                      lastName: "",
                                      handicap: "",
                                    },
                                  ]
                                : prev.guests.filter((_, idx) => idx !== index),
                          }))
                        }
                      >
                        Remove
                      </Button>
                    </div>
                    <div className="mt-3 grid gap-3 md:grid-cols-2">
                      <label className="flex flex-col gap-2">
                        <span className="text-xs font-semibold text-muted-foreground">
                          First name
                        </span>
                        <Input
                          value={guest.firstName}
                          onChange={(event) =>
                            setForm((prev) => ({
                              ...prev,
                              guests: prev.guests.map((entry, idx) =>
                                idx === index
                                  ? { ...entry, firstName: event.target.value }
                                  : entry,
                              ),
                            }))
                          }
                          required
                        />
                      </label>
                      <label className="flex flex-col gap-2">
                        <span className="text-xs font-semibold text-muted-foreground">
                          Last name
                        </span>
                        <Input
                          value={guest.lastName}
                          onChange={(event) =>
                            setForm((prev) => ({
                              ...prev,
                              guests: prev.guests.map((entry, idx) =>
                                idx === index
                                  ? { ...entry, lastName: event.target.value }
                                  : entry,
                              ),
                            }))
                          }
                        />
                      </label>
                      <label className="flex flex-col gap-2">
                        <span className="text-xs font-semibold text-muted-foreground">
                          Email
                        </span>
                        <Input
                          type="email"
                          value={guest.email}
                          onChange={(event) =>
                            setForm((prev) => ({
                              ...prev,
                              guests: prev.guests.map((entry, idx) =>
                                idx === index
                                  ? { ...entry, email: event.target.value }
                                  : entry,
                              ),
                            }))
                          }
                          placeholder="guest@example.com"
                        />
                      </label>
                      <label className="flex flex-col gap-2">
                        <span className="text-xs font-semibold text-muted-foreground">
                          Phone number
                        </span>
                        <Input
                          value={guest.phoneNumber}
                          onChange={(event) =>
                            setForm((prev) => ({
                              ...prev,
                              guests: prev.guests.map((entry, idx) =>
                                idx === index
                                  ? { ...entry, phoneNumber: event.target.value }
                                  : entry,
                              ),
                            }))
                          }
                          placeholder="+234..."
                        />
                      </label>
                      <label className="flex flex-col gap-2">
                        <span className="text-xs font-semibold text-muted-foreground">
                          Handicap
                        </span>
                        <Input
                          type="number"
                          step="any"
                          value={guest.handicap}
                          onChange={(event) =>
                            setForm((prev) => ({
                              ...prev,
                              guests: prev.guests.map((entry, idx) =>
                                idx === index
                                  ? { ...entry, handicap: event.target.value }
                                  : entry,
                              ),
                            }))
                          }
                          placeholder="12.4"
                        />
                      </label>
                    </div>
                  </div>
                ))}

                <Button
                  type="button"
                  variant="outline"
                  className="w-full"
                  onClick={() =>
                    setForm((prev) => ({
                      ...prev,
                      guests: [
                        ...prev.guests,
                        { email: "", phoneNumber: "", firstName: "", lastName: "", handicap: "" },
                      ],
                    }))
                  }
                >
                  <UserPlus className="mr-2 h-4 w-4" />
                  Add another guest
                </Button>
              </div>
            </section>
          ) : null}

          {showScopes ? (
            <ScopeEditor
              scopeType={form.scopeType}
              onScopeTypeChange={(scopeType) =>
                setForm((prev) => ({ ...prev, scopeType }))
              }
              teamId={form.teamId}
              onTeamIdChange={(teamId) => setForm((prev) => ({ ...prev, teamId }))}
              playerAccountId={form.playerAccountId}
              onPlayerAccountIdChange={(playerAccountId) =>
                setForm((prev) => ({ ...prev, playerAccountId }))
              }
              teams={teams}
              playerOptions={confirmedPlayers}
              holeSelection={form.holeSelection}
              onHoleSelectionChange={(holeSelection) =>
                setForm((prev) => ({ ...prev, holeSelection }))
              }
              holeNumbers={form.holeNumbers}
              onHoleNumbersChange={(holeNumbers) =>
                setForm((prev) => ({ ...prev, holeNumbers }))
              }
              holesPerRound={tournamentQuery.data?.holesPerRound}
            />
          ) : null}

          <section className="rounded-xl border border-border bg-card p-4">
            <p className="text-xs font-semibold text-muted-foreground">
              Approval note
            </p>
            <Input
              value={form.approvalNote}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, approvalNote: event.target.value }))
              }
              placeholder="Optional operational note"
              className="mt-3"
            />
          </section>
        </div>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="text-xs text-muted-foreground">
            Source: <span className="font-semibold text-foreground">{form.source}</span> •{" "}
            Role:{" "}
            <span className="font-semibold text-foreground">
              {form.registrationRole}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setForm(INITIAL_FORM);
                setAccountDropdownOpen(false);
              }}
              disabled={mutation.isPending}
            >
              Reset
            </Button>
            <Button type="submit" disabled={submitDisabled}>
              <UserPlus className="mr-2 h-4 w-4" />
              {mutation.isPending ? "Adding…" : "Add participant(s)"}
            </Button>
          </div>
        </div>
      </form>

      <section className="mt-6 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-foreground">
            Added participants ({registrations.length})
          </h2>
          <RegistrationsExportMenu
            disabled={registrations.length === 0}
            onExport={(kind, format) =>
              format === "csv"
                ? exportRegistrationsCsv(registrations, kind, `tournament-${tournamentId}`)
                : void exportRegistrationsPdf(
                    registrations,
                    kind,
                    `tournament-${tournamentId}`,
                    tournamentQuery.data?.name,
                    undefined,
                    tournamentLogoUrls(tournamentQuery.data?.sponsorships),
                  )
            }
          />
        </div>
        <RegistrationsTable
          registrations={visibleRegistrations.slice(
            (participantsPage - 1) * participantsPageSize,
            participantsPage * participantsPageSize,
          )}
          isLoading={registrationsQuery.isLoading}
          searchQuery={participantsQuery}
          onSearchQueryChange={(q) => {
            setParticipantsQuery(q);
            setParticipantsPage(1);
          }}
          emptyMessage={participantsQuery.trim() ? `No participant matches “${participantsQuery.trim()}”.` : "No participants added yet."}
          exportName={`tournament-${tournamentId}-participants`}
          tournamentId={tournamentId}
          tournamentName={tournamentQuery.data?.name}
          pagination={{
            page: participantsPage,
            pageSize: participantsPageSize,
            total: visibleRegistrations.length,
            label: "participants",
            showPageSizeControl: true,
            onPageChange: setParticipantsPage,
            onPageSizeChange: (size) => {
              setParticipantsPageSize(size);
              setParticipantsPage(1);
            },
          }}
          onSetStatus={async (rows, status, done) => {
            const results = await Promise.allSettled(
              rows.map((r) =>
                statusMutation.mutateAsync({ registrationId: r.id, payload: { status }, tournamentId }),
              ),
            );
            const failed = results.filter((x) => x.status === "rejected").length;
            if (failed) toast.error(`${failed} of ${rows.length} could not be updated`);
            else toast.success(`${rows.length} participant${rows.length === 1 ? "" : "s"} updated`);
            done();
          }}
          onPermissions={setPermissionsRegistration}
        />
      </section>

      <ScoringPermissionsDialog
        open={Boolean(permissionsRegistration)}
        onOpenChange={(open) => {
          if (!open) setPermissionsRegistration(null);
        }}
        tournamentId={tournamentId}
        registration={permissionsRegistration}
        registrations={registrations}
        teams={teams}
        holesPerRound={tournamentQuery.data?.holesPerRound}
      />
    </div>
  );
}

function accountLabel(account: Account) {
  return (
    [account.firstName, account.lastName].filter(Boolean).join(" ") ||
    account.username ||
    account.email ||
    account.id
  );
}

function parseBulkLines(input: string) {
  return input
    .split(/\r?\n|,/g)
    .map((value) => value.trim())
    .filter(Boolean);
}

function confirmedPlayerOptions(registrations: TournamentRegistration[]) {
  return registrations
    .filter((registration) => {
      const status = registration.status ?? "pending";
      const role = registration.registrationRole ?? registration.registration_role ?? "player";
      const accountId = registration.accountId ?? registration.account_id;
      return status === "confirmed" && role === "player" && Boolean(accountId);
    })
    .map((registration) => ({
      value: registration.accountId ?? registration.account_id ?? "",
      label: registrationDisplayName(registration),
    }))
    .filter((option) => Boolean(option.value));
}

function registrationDisplayName(registration: TournamentRegistration) {
  const firstName = registration.firstName ?? "";
  const lastName = registration.lastName ?? "";
  const username = registration.username ?? "";
  const email = registration.email ?? "";

  const name = [firstName, lastName].filter(Boolean).join(" ").trim();
  return name || username || email || registration.accountId || registration.account_id || registration.id || "Participant";
}

function buildScopes(
  form: Pick<ParticipantFormState, "scopeType" | "teamId" | "playerAccountId" | "holeSelection" | "holeNumbers">,
) {
  if (!form.scopeType || form.scopeType === "none") return [];

  // Empty/omitted holeNumbers means ALL holes (whole field).
  const holeNumbers =
    form.holeSelection === "specific" && form.holeNumbers.length
      ? Array.from(new Set(form.holeNumbers)).sort((a, b) => a - b)
      : undefined;

  if (form.scopeType === "tournament") {
    return [
      {
        scopeType: "tournament",
        teamId: undefined,
        playerAccountId: undefined,
        holeNumbers,
      } satisfies ScoringScope,
    ];
  }

  if (form.scopeType === "team") {
    if (!form.teamId) return [];
    return [
      {
        scopeType: "team",
        teamId: form.teamId,
        playerAccountId: undefined,
        holeNumbers,
      } satisfies ScoringScope,
    ];
  }

  if (form.scopeType === "player") {
    if (!form.playerAccountId) return [];
    return [
      {
        scopeType: "player",
        teamId: undefined,
        playerAccountId: form.playerAccountId,
        holeNumbers,
      } satisfies ScoringScope,
    ];
  }

  return [];
}

function buildParticipants({
  form,
  scopes,
}: {
  form: ParticipantFormState;
  scopes: ScoringScope[];
}): TournamentParticipantInput[] {
  const shared: Pick<
    TournamentParticipantInput,
    "registrationRole" | "approvalNote" | "scoringScopes"
  > = {
    registrationRole: form.registrationRole,
    approvalNote: form.approvalNote.trim() || undefined,
    scoringScopes: scopes.length ? scopes : undefined,
  };

  if (form.source === "account") {
    return form.selectedAccountIds.map((accountId) => ({
      ...shared,
      accountId,
    }));
  }

  if (form.source === "email") {
    return parseBulkLines(form.bulkEmail).map((email) => ({
      ...shared,
      email,
    }));
  }

  if (form.source === "tybid") {
    return parseBulkLines(form.bulkTybid).map((tybid) => ({
      ...shared,
      tybid,
    }));
  }

  if (form.source === "guest") {
    return form.guests.reduce<TournamentParticipantInput[]>((participants, guest) => {
      const firstName = guest.firstName.trim();
      if (!firstName) {
        return participants;
      }
      const email = guest.email.trim();
      const phoneNumber = guest.phoneNumber.trim();
      const handicap = Number.parseFloat(guest.handicap);
      participants.push({
        ...shared,
        guest: true,
        firstName,
        email: email || undefined,
        phoneNumber: phoneNumber || undefined,
        lastName: guest.lastName.trim() || undefined,
        handicap: Number.isNaN(handicap) ? undefined : handicap,
      });
      return participants;
    }, []);
  }

  return [];
}

function ScopeEditor({
  scopeType,
  onScopeTypeChange,
  teamId,
  onTeamIdChange,
  playerAccountId,
  onPlayerAccountIdChange,
  teams,
  playerOptions,
  holeSelection,
  onHoleSelectionChange,
  holeNumbers,
  onHoleNumbersChange,
  holesPerRound,
}: {
  scopeType: ScopeType;
  onScopeTypeChange: (value: ScopeType) => void;
  teamId: string;
  onTeamIdChange: (value: string) => void;
  playerAccountId: string;
  onPlayerAccountIdChange: (value: string) => void;
  teams: TournamentTeam[];
  playerOptions: Array<{ label: string; value: string }>;
  holeSelection: HoleSelection;
  onHoleSelectionChange: (value: HoleSelection) => void;
  holeNumbers: number[];
  onHoleNumbersChange: (value: number[]) => void;
  holesPerRound?: number | null;
}) {
  return (
    <section className={cn("rounded-xl border border-border bg-card p-4")}>
      <p className="text-xs font-semibold text-muted-foreground">Scoring scope</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <label className="flex flex-col gap-2">
          <span className="text-xs font-semibold text-muted-foreground">
            Scope
          </span>
          <Select value={scopeType} onValueChange={(value) => onScopeTypeChange(value as ScopeType)}>
            <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
              <SelectValue placeholder="Select scope" />
            </SelectTrigger>
            <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
              <SelectItem value="none">None</SelectItem>
              <SelectItem value="tournament">Tournament</SelectItem>
              <SelectItem value="team">Team</SelectItem>
              <SelectItem value="player">Player</SelectItem>
            </SelectContent>
          </Select>
        </label>

        {scopeType === "team" ? (
          <label className="flex flex-col gap-2">
            <span className="text-xs font-semibold text-muted-foreground">
              Team
            </span>
            <Select value={teamId} onValueChange={onTeamIdChange}>
              <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
                <SelectValue placeholder="Select team" />
              </SelectTrigger>
              <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
                {teams
                  .filter((team) => Boolean(team.id))
                  .map((team) => (
                    <SelectItem key={team.id} value={team.id ?? ""}>
                      {team.teamName ?? team.id ?? "Team"}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </label>
        ) : null}

        {scopeType === "player" ? (
          <label className="flex flex-col gap-2 md:col-span-2">
            <span className="text-xs font-semibold text-muted-foreground">
              Player
            </span>
            <Select value={playerAccountId} onValueChange={onPlayerAccountIdChange}>
              <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
                <SelectValue placeholder="Select player" />
              </SelectTrigger>
              <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
                {playerOptions.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
        ) : null}

        {scopeType !== "none" ? (
          <div className="md:col-span-2">
            <HoleSelector
              selection={holeSelection}
              onSelectionChange={onHoleSelectionChange}
              holeNumbers={holeNumbers}
              onHoleNumbersChange={onHoleNumbersChange}
              holesPerRound={holesPerRound}
            />
          </div>
        ) : null}
      </div>
    </section>
  );
}
