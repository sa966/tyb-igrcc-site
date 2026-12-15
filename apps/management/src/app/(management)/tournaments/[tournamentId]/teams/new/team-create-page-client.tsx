"use client";

import { PageTitle } from "@/components/ops/page-kit";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import type { TournamentRegistration, TournamentTeam } from "@/api/schemas/tournament.schema";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  useCreateTournamentTeams,
  useTournament,
  useTournamentRegistrations,
  useTournamentTeams,
} from "@/hooks/api/use-tournaments";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { useCanManage } from "@/hooks/use-access";

type RegistrationOption = {
  value: string;
  label: string;
  registration: TournamentRegistration;
};

export function CreateTournamentTeamPageClient({
  tournamentId,
}: {
  tournamentId: string;
}) {
  const canManage = useCanManage();
  const router = useRouter();
  const tournamentQuery = useTournament(tournamentId);
  const registrationsQuery = useTournamentRegistrations(tournamentId);
  const teamsQuery = useTournamentTeams(tournamentId);
  const createTeamMutation = useCreateTournamentTeams(tournamentId);

  const [teamName, setTeamName] = useState("");
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([]);
  const [search, setSearch] = useState("");

  const teams = useMemo(() => teamsQuery.data ?? [], [teamsQuery.data]);
  const registrations = useMemo(
    () => registrationsQuery.data ?? [],
    [registrationsQuery.data],
  );

  const registrationsCombined = useMemo(() => {
    const byId = new Map<string, TournamentRegistration>();
    const add = (items: Array<TournamentRegistration | null | undefined>) => {
      items.forEach((item) => {
        if (!item?.id) return;
        byId.set(item.id, item);
      });
    };

    const tournament = tournamentQuery.data;
    add(registrations);
    add(tournament?.registrations ?? []);
    add(tournament?.pendingRegistrations ?? []);
    add(
      (tournament as unknown as { pending_registrations?: TournamentRegistration[] | null })
        ?.pending_registrations ?? [],
    );

    return Array.from(byId.values());
  }, [registrations, tournamentQuery.data]);

  const inTeamByAccountId = useMemo(() => {
    const accountIds = new Set<string>();
    const teamNameByAccountId = new Map<string, string>();
    teams.forEach((team) => {
      const name = team.teamName ?? "";
      extractMemberAccountIds(team.members)
        .filter(Boolean)
        .forEach((accountId) => {
          accountIds.add(accountId);
          if (name && !teamNameByAccountId.has(accountId)) {
            teamNameByAccountId.set(accountId, name);
          }
        });
    });
    return { accountIds, teamNameByAccountId };
  }, [teams]);

  const registrationOptions = useMemo<RegistrationOption[]>(
    () =>
      registrationsCombined
        .filter((registration) => {
          const status = registration.status ?? "pending";
          const accountId = registration.accountId ?? registration.account_id;
          return status === "confirmed" && Boolean(accountId);
        })
        .map((registration) => {
          const accountId = registration.accountId ?? registration.account_id ?? "";
          return {
            value: accountId,
            label: registrationDisplayName(registration),
            registration,
          };
        }),
    [registrationsCombined],
  );

  const filteredOptions = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return registrationOptions;

    return registrationOptions.filter((option) => {
      const role =
        option.registration.registrationRole ??
        option.registration.registration_role ??
        "player";
      const teamName =
        option.registration.teamName ??
        (option.registration as unknown as { team_name?: string | null }).team_name ??
        inTeamByAccountId.teamNameByAccountId.get(option.value) ??
        "";
      const searchable = `${option.label} ${role} ${teamName}`.toLowerCase();
      return searchable.includes(query);
    });
  }, [inTeamByAccountId.teamNameByAccountId, registrationOptions, search]);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const trimmedName = teamName.trim();
    if (!trimmedName) {
      toast.error("Team name is required.");
      return;
    }

    if (selectedAccountIds.length === 0) {
      toast.error("Select at least one participant.");
      return;
    }

    createTeamMutation.mutate(
      {
        teams: [
          {
            teamName: trimmedName,
            members: selectedAccountIds,
          },
        ],
      },
      {
        onSuccess: () => {
          toast.success("Team created");
          router.push(`/tournaments/${tournamentId}?tab=draw`);
        },
        onError: (error: unknown) => {
          toast.error(getErrorMessage(error, "Unable to create team"));
        },
      },
    );
  };

  return (
    <div className="mx-auto w-full max-w-5xl space-y-4 px-3 pb-12 pt-6 md:px-6">
      <PageTitle
        title="New team"
        back={
          <Link href={`/tournaments/${tournamentId}?tab=draw`} className="hover:text-foreground">
            ← Tournament
          </Link>
        }
      />

      <form
        onSubmit={handleSubmit}
        className="rounded-lg border border-border bg-card p-4"
      >
        <label className="flex flex-col gap-2">
          <span className="text-xs font-semibold text-muted-foreground">
            Team name
          </span>
          <input
            value={teamName}
            onChange={(event) => setTeamName(event.target.value)}
            required
            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </label>

        {registrationOptions.length === 0 ? (
          <p className="mt-4 rounded-md border border-border bg-muted px-4 py-3 text-sm text-muted-foreground">
            No confirmed participants available yet.
          </p>
        ) : (
          <div className="mt-4 rounded-md border border-border bg-card px-4 py-3">
            <p className="text-xs font-semibold text-muted-foreground">
              Participants
            </p>
            <div className="mt-2">
              <label className="flex flex-col gap-2">
                <span className="text-[11px] font-semibold text-muted-foreground">
                  Search
                </span>
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search name, email, role…"
                  className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </label>
            </div>
            <div className="mt-2 space-y-2">
              {filteredOptions.length === 0 ? (
                <p className="rounded-md border border-dashed border-border bg-muted px-3 py-2 text-sm text-muted-foreground">
                  No participants match your search.
                </p>
              ) : null}
              {filteredOptions.map((option) => {
                const checked = selectedAccountIds.includes(option.value);
                const role =
                  option.registration.registrationRole ??
                  option.registration.registration_role ??
                  "player";
                const teamId =
                  option.registration.teamId ??
                  (option.registration as unknown as { team_id?: string | null }).team_id ??
                  "";
                const inTeamFlag =
                  option.registration.inTeam ??
                  (option.registration as unknown as { in_team?: boolean | null }).in_team ??
                  null;
                const inTeam =
                  Boolean(inTeamFlag ?? false) ||
                  Boolean(teamId) ||
                  inTeamByAccountId.accountIds.has(option.value);
                const teamName =
                  option.registration.teamName ??
                  (option.registration as unknown as { team_name?: string | null }).team_name ??
                  inTeamByAccountId.teamNameByAccountId.get(option.value) ??
                  "";

                return (
                  <label
                    key={option.value}
                    className={cn(
                      "flex items-center gap-3 rounded-lg border px-2 py-1.5 text-sm transition",
                      inTeam
                        ? "cursor-not-allowed border-border bg-muted text-muted-foreground"
                        : checked
                        ? "border-border bg-muted text-foreground"
                        : "border-transparent text-foreground hover:border-primary/25",
                    )}
                  >
                    <Checkbox
                      checked={checked}
                      disabled={inTeam}
                      onCheckedChange={(state) => {
                        if (inTeam) return;
                        const isChecked = state === true;
                        setSelectedAccountIds((prev) =>
                          isChecked
                            ? [...prev, option.value]
                            : prev.filter((value) => value !== option.value),
                        );
                      }}
                    />
                    <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
                      <span className={cn("min-w-0 truncate", checked && "opacity-70")}>
                        {option.label}
                      </span>
                      <div className="flex items-center gap-2">
                        {inTeam ? (
                          <span className="shrink-0 rounded-full border border-border bg-muted px-2 py-0.5 text-[10px] font-semibold text-muted-foreground">
                            In team{teamName ? `: ${teamName}` : ""}
                          </span>
                        ) : null}
                        <RolePill role={role} subdued={checked || inTeam} />
                      </div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
          {canManage ? (
            <Button
              type="submit"
              disabled={createTeamMutation.isPending}
            >
              {createTeamMutation.isPending ? "Creating…" : "Create team"}
            </Button>
          ) : null}
        </div>
      </form>
    </div>
  );
}

function RolePill({ role, subdued = false }: { role: string; subdued?: boolean }) {
  const normalized = role.toLowerCase();
  const label = normalized.replaceAll("_", " ");

  const tone =
    normalized === "marshal"
      ? "danger"
      : normalized === "official"
        ? "accent"
        : normalized === "spectator"
          ? "neutral"
          : "success";

  const toneClasses =
    tone === "success"
      ? "border-primary/35 bg-muted text-primary"
      : tone === "danger"
        ? "border-red-200 bg-red-50 text-red-700"
        : tone === "accent"
          ? "border-blue-700/25 bg-[#eff6ff] text-blue-700"
          : "border-primary/15 bg-white text-foreground";

  return (
    <span
      className={cn(
        "shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase",
        toneClasses,
        subdued && "opacity-60",
      )}
    >
      {label}
    </span>
  );
}

function extractMemberAccountIds(members: TournamentTeam["members"] | undefined | null) {
  if (!members?.length) return [];
  return members
    .map((member) => member?.accountId ?? (member as unknown as { account_id?: string | null })?.account_id ?? "")
    .filter(Boolean);
}

function registrationDisplayName(registration: TournamentRegistration) {
  const firstName = registration.firstName ?? "";
  const lastName = registration.lastName ?? "";
  const username = registration.username ?? "";
  const email = registration.email ?? "";

  const name = [firstName, lastName].filter(Boolean).join(" ").trim();
  return (
    name ||
    username ||
    email ||
    registration.accountId ||
    registration.account_id ||
    registration.id ||
    "Participant"
  );
}

