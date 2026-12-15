"use client";

import { AccountLink } from "@/components/ops/account-link";

import { DetailHeader } from "@/components/ops/detail-header";

import { FilterMenu, RowMenu, SearchBox, TabNav } from "@/components/ops/page-kit";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useRef, useState, type ReactNode } from "react";
import { format } from "date-fns";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ImagePlus,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { DeleteTournamentDialog, type TournamentToDelete } from "@/components/tournaments/delete-tournament-dialog";

import type { Scorecard } from "@/api/schemas/scorecards.schema";
import { formatDateSafe } from "@/lib/dates";
import type { ColumnDef } from "@tanstack/react-table";
import { AppDataTable } from "@/components/ui/app-table";
import { tournamentLogoUrls } from "@/lib/export-pdf";
import { MissingScoresCard } from "@/features/tournaments/components/missing-scores-card";
import { HandicapChartCard } from "@/features/tournaments/components/handicap-chart-card";
import { RegistrationsExportMenu } from "@/features/tournaments/components/registrations-export-menu";
import { RegistrationsTable, exportRegistrationsCsv, exportRegistrationsPdf, registrationDrawName, registrationMatchesQuery, registrationName, registrationRole, registrationTeeTime, teeLabel } from "@/features/tournaments/components/registrations-table";
import { formatCurrencySafe } from "@/lib/currency";
import { TournamentStatusBadge } from "@/components/tournaments/tournament-status-badge";
import { InfoGrid } from "@/components/ui/info-grid";
import type {
  CreateTournamentRequest,
  CreateTournamentRoundRequest,
  UpdateTournamentRequest,
  Prize,
  Tournament,
  TournamentRegistration,
  TournamentRound,
  TournamentTeam,
} from "@/api/schemas/tournament.schema";
import { ScorecardMatrix } from "@/components/scorecards/scorecard-matrix";
import {
  AppDialogActionButton,
  AppDialogSection,
  AppFormDialog,
} from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import {
  MarshalModePanel,
  ScoringPermissionsDialog,
} from "@/features/tournaments";
import { useLookup } from "@/hooks/api/use-lookup";
import { useUploadMedia } from "@/hooks/api/use-media";
import { useRoundStandings } from "@/hooks/api/use-round-standings";
import { useRoundScorecard } from "@/hooks/api/use-rounds";
import {
  useAddMembersToTeam,
  useConfirmTournamentPayment,
  useCreateTournament,
  useCreateTournamentRound,
  useNotifyTournamentRegistrants,
  useRemoveMembersFromTeam,
  useTournament,
  useTournamentRegistrations,
  useTournamentRounds,
  useTournamentScoreboard,
  useTournamentTeams,
  useUpdateRegistrationStatus,
  useUpdateTournament,
} from "@/hooks/api/use-tournaments";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { getErrorMessage } from "@/lib/errors";
import { transformRoundStandings } from "@/lib/leaderboard-transforms";
import { cn } from "@/lib/utils";
import { Panel } from "@/components/ops/panel";
import { useListReturnHref, withListReturn } from "@/hooks/use-list-navigation";
import { useUrlState } from "@/hooks/use-url-state";
import { useCanManage } from "@/hooks/use-access";

type TournamentEditorMode = "create" | "edit";
const TOURNAMENT_SECTIONS = [
  { value: "overview", label: "Overview" },
  { value: "entries", label: "Entries" },
  { value: "draw", label: "Draw & rounds" },
  { value: "scoring", label: "Scoring" },
];
const TOURNAMENT_SECTION_VALUES = TOURNAMENT_SECTIONS.map((section) => section.value);
const ENTRY_FILTERS = [
  { value: "all", label: "All entries" },
  { value: "player", label: "Players" },
  { value: "marshal", label: "Marshals" },
  { value: "official", label: "Officials" },
  { value: "spectator", label: "Spectators" },
  { value: "no_scores", label: "Players without scores" },
];

type RoundFormState = {
  roundNumber: string;
  name: string;
  startDate: string;
  startTime: string;
  holeType: "front_9" | "back_9" | "full_18";
  gameFormatId: string;
  notes: string;
};

type PrizeFormEntry = {
  position: string;
  prizeType: string;
  amount: string;
};

type SponsorLogoFormEntry = {
  label: string;
  imageUrl: string;
};

type TournamentFormState = {
  name: string;
  description: string;
  tournamentType: string;
  format: string;
  scoringMode: string;
  status: string;
  registrationStartDate: string;
  registrationEndDate: string;
  /** Blank = scoring open immediately; otherwise scoring is locked for non-admins until this moment. */
  scoringOpensAt: string;
  startDate: string;
  endDate: string;
  maxParticipants: string;
  minParticipants: string;
  entryFee: string;
  /** Blank = same as entryFee. */
  entryFeeMember: string;
  entryFeeNonMember: string;
  /** Percent of the registration-frozen handicap used for net (0-100). */
  handicapAllowance: string;
  handicapRequired: boolean;
  isActive: boolean;
  isPublic: boolean;
  minHandicap: string;
  maxHandicap: string;
  numberOfRounds: string;
  participationType: string;
  rules: string;
  termsAndConditions: string;
  prizes: PrizeFormEntry[];
  sponsorLogos: SponsorLogoFormEntry[];
};

type RegistrationOption = {
  value: string;
  label: string;
  registration: TournamentRegistration;
};

const INITIAL_ROUND_FORM: RoundFormState = {
  roundNumber: "1",
  name: "",
  startDate: "",
  startTime: "08:00:00",
  holeType: "full_18",
  gameFormatId: "",
  notes: "",
};

const createEmptyPrizeEntry = (): PrizeFormEntry => ({
  position: "",
  prizeType: "",
  amount: "",
});

const createInitialTournamentForm = (): TournamentFormState => {
  const now = new Date();
  const today = format(now, "yyyy-MM-dd");
  return {
  name: "",
  description: "",
  tournamentType: "stroke_play",
  format: "team",
  scoringMode: "gross",
  status: "draft",
  registrationStartDate: format(now, "yyyy-MM-dd'T'HH:mm"),
  registrationEndDate: `${today}T23:59`,
  scoringOpensAt: "",
  startDate: today,
  endDate: today,
  maxParticipants: "",
  minParticipants: "",
  entryFee: "",
  entryFeeMember: "",
  entryFeeNonMember: "",
  handicapAllowance: "100",
  handicapRequired: true,
  isActive: true,
  isPublic: true,
  minHandicap: "",
  maxHandicap: "",
  numberOfRounds: "",
  participationType: "all",
  rules: "",
  termsAndConditions: "",
  prizes: [createEmptyPrizeEntry()],
  sponsorLogos: [],
  };
};

const mapPrizesToFormEntries = (prizes?: Prize[]): PrizeFormEntry[] => {
  if (!prizes || prizes.length === 0) {
    return [createEmptyPrizeEntry()];
  }

  return prizes.map((prize) => ({
    position: typeof prize.position === "number" ? String(prize.position) : "",
    prizeType: prize.prizeType ?? prize.description ?? "",
    amount: typeof prize.amount === "number" ? String(prize.amount) : "",
  }));
};

const ensurePrizeEntries = (entries: PrizeFormEntry[]) =>
  entries.length > 0 ? entries : [createEmptyPrizeEntry()];

const mapSponsorshipsToFormEntries = (
  sponsorships?: Array<Record<string, unknown>> | null,
): SponsorLogoFormEntry[] => {
  if (!sponsorships || sponsorships.length === 0) return [];
  return sponsorships.map((entry) => ({
    label: typeof entry.label === "string" ? entry.label : "",
    imageUrl:
      typeof entry.imageUrl === "string"
        ? entry.imageUrl
        : typeof entry.image_url === "string"
          ? entry.image_url
          : "",
  }));
};

const toDateInput = (value?: string | null) => {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value.slice(0, 10);
  return format(parsed, "yyyy-MM-dd");
};

const toDateTimeLocalInput = (value?: string | null) => {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  const offset = parsed.getTimezoneOffset();
  const local = new Date(parsed.getTime() - offset * 60_000);
  return local.toISOString().slice(0, 16);
};

const toNumericInput = (value?: number | null) =>
  typeof value === "number" && Number.isFinite(value) ? String(value) : "";

const buildFormFromTournament = (tournament: Tournament): TournamentFormState => ({
  name: tournament.name ?? "",
  description: tournament.description ?? "",
  tournamentType: tournament.tournamentType ?? "stroke_play",
  format: tournament.format ?? "team",
  scoringMode: tournament.scoringMode ?? "gross",
  status: tournament.status ?? "draft",
  registrationStartDate: toDateTimeLocalInput(tournament.registrationStartDate),
  registrationEndDate: toDateTimeLocalInput(tournament.registrationEndDate),
  scoringOpensAt: toDateTimeLocalInput(tournament.scoringOpensAt),
  startDate: toDateInput(tournament.startDate),
  endDate: toDateInput(tournament.endDate),
  maxParticipants: toNumericInput(tournament.maxParticipants),
  minParticipants: toNumericInput(tournament.minParticipants),
  entryFee: toNumericInput(tournament.entryFee),
  entryFeeMember: toNumericInput(tournament.entryFeeMember),
  entryFeeNonMember: toNumericInput(tournament.entryFeeNonMember),
  handicapAllowance: toNumericInput(tournament.handicapAllowance ?? 100),
  handicapRequired: tournament.handicapRequired ?? true,
  isActive: tournament.isActive ?? true,
  isPublic: tournament.isPublic ?? true,
  minHandicap: toNumericInput(tournament.minHandicap),
  maxHandicap: toNumericInput(tournament.maxHandicap),
  numberOfRounds: toNumericInput(tournament.numberOfRounds),
  // Tournaments created before this column existed come back as "all"; the
  // fallback keeps an unrelated null from clearing the editor's selection.
  participationType: tournament.participationType ?? "all",
  rules: tournament.rules ?? "",
  termsAndConditions: tournament.termsAndConditions ?? "",
  prizes: ensurePrizeEntries(mapPrizesToFormEntries(tournament.prizes)),
  sponsorLogos: mapSponsorshipsToFormEntries(tournament.sponsorships),
});

export function TournamentEditorPageClient({
  mode,
  tournamentId,
}: {
  mode: TournamentEditorMode;
  tournamentId?: string;
}) {
  const canManage = useCanManage();
  const router = useRouter();
  const tournamentListHref = useListReturnHref("/tournaments");
  const tournamentQuery = useTournament(mode === "edit" ? tournamentId : undefined);
  const createTournamentMutation = useCreateTournament();
  const updateTournamentMutation = useUpdateTournament(tournamentId ?? "");

  const baseForm = useMemo(
    () =>
      mode === "edit" && tournamentQuery.data
        ? buildFormFromTournament(tournamentQuery.data)
        : createInitialTournamentForm(),
    [mode, tournamentQuery.data],
  );
  const [formDraft, setFormDraft] = useState<TournamentFormState | null>(
    mode === "create" ? createInitialTournamentForm() : null,
  );
  const sponsorLogoFileInputRef = useRef<HTMLInputElement | null>(null);
  const [sponsorLogoUploadIndex, setSponsorLogoUploadIndex] = useState<number | null>(null);
  const uploadSponsorLogoMutation = useUploadMedia();

  const form = formDraft ?? baseForm;
  const setForm = (
    updater:
      | TournamentFormState
      | ((previous: TournamentFormState) => TournamentFormState),
  ) => {
    setFormDraft((previous) => {
      const current = previous ?? baseForm;
      return typeof updater === "function"
        ? updater(current)
        : updater;
    });
  };

  const handleAddPrizeRow = () => {
    setForm((prev) => ({
      ...prev,
      prizes: [...prev.prizes, createEmptyPrizeEntry()],
    }));
  };

  const handleRemovePrizeRow = (index: number) => {
    setForm((prev) => ({
      ...prev,
      prizes: ensurePrizeEntries(prev.prizes.filter((_, idx) => idx !== index)),
    }));
  };

  const handlePrizeChange = (
    index: number,
    field: keyof PrizeFormEntry,
    value: string,
  ) => {
    setForm((prev) => ({
      ...prev,
      prizes: prev.prizes.map((entry, idx) =>
        idx === index
          ? {
              ...entry,
              [field]: value,
            }
          : entry,
      ),
    }));
  };

  const handleAddSponsorLogoRow = () => {
    setForm((prev) => ({
      ...prev,
      sponsorLogos: [...prev.sponsorLogos, { label: "", imageUrl: "" }],
    }));
  };

  const handleRemoveSponsorLogoRow = (index: number) => {
    setForm((prev) => ({
      ...prev,
      sponsorLogos: prev.sponsorLogos.filter((_, idx) => idx !== index),
    }));
  };

  const handleSponsorLogoChange = (
    index: number,
    field: keyof SponsorLogoFormEntry,
    value: string,
  ) => {
    setForm((prev) => ({
      ...prev,
      sponsorLogos: prev.sponsorLogos.map((entry, idx) =>
        idx === index ? { ...entry, [field]: value } : entry,
      ),
    }));
  };

  const handleMoveSponsorLogo = (index: number, direction: -1 | 1) => {
    setForm((prev) => {
      const target = index + direction;
      if (target < 0 || target >= prev.sponsorLogos.length) return prev;
      const next = prev.sponsorLogos.slice();
      [next[index], next[target]] = [next[target], next[index]];
      return { ...prev, sponsorLogos: next };
    });
  };

  const handleTriggerSponsorLogoUpload = (index: number) => {
    setSponsorLogoUploadIndex(index);
    sponsorLogoFileInputRef.current?.click();
  };

  const handleSponsorLogoFileSelected = (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    const index = sponsorLogoUploadIndex;
    event.target.value = "";
    if (!file || index === null) return;

    uploadSponsorLogoMutation.mutate(
      { files: [file] },
      {
        onSuccess: (items) => {
          const url = items[0]?.url;
          if (!url) {
            toast.error("Upload succeeded but no file URL was returned.");
            return;
          }
          handleSponsorLogoChange(index, "imageUrl", url);
          toast.success("Logo uploaded");
        },
        onError: (error: unknown) => {
          toast.error(getErrorMessage(error, "Unable to upload logo"));
        },
        onSettled: () => setSponsorLogoUploadIndex(null),
      },
    );
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!form.name || !form.startDate || !form.endDate) {
      toast.error("Name, start date, and end date are required.");
      return;
    }

    // Dates: yyyy-MM-dd strings compare correctly as strings.
    if (form.endDate < form.startDate) {
      toast.error("End date can't be before the start date.");
      return;
    }
    if (form.registrationStartDate && form.registrationEndDate) {
      if (new Date(form.registrationEndDate) < new Date(form.registrationStartDate)) {
        toast.error("Registration can't close before it opens.");
        return;
      }
    }
    if (form.registrationEndDate) {
      // Registration must close no later than the tournament's start day
      // (end of that day, local time).
      const tournamentStart = new Date(`${form.startDate}T23:59:59`);
      if (new Date(form.registrationEndDate) > tournamentStart) {
        toast.error("Registration must close on or before the tournament start date.");
        return;
      }
    }

    const parsedMinHandicap = Number.parseFloat(form.minHandicap);
    const parsedMaxHandicap = Number.parseFloat(form.maxHandicap);
    const hasMinHandicap = !Number.isNaN(parsedMinHandicap);
    const hasMaxHandicap = !Number.isNaN(parsedMaxHandicap);

    if (
      form.handicapRequired &&
      hasMinHandicap &&
      hasMaxHandicap &&
      parsedMinHandicap > parsedMaxHandicap
    ) {
      toast.error("Minimum handicap cannot be greater than maximum handicap.");
      return;
    }

    const parseFee = (value: string): number | undefined => {
      const trimmed = value.trim();
      if (!trimmed) return undefined;
      const parsed = Number.parseFloat(trimmed);
      return Number.isNaN(parsed) ? undefined : parsed;
    };
    const parsedMemberFee = parseFee(form.entryFeeMember);
    const parsedNonMemberFee = parseFee(form.entryFeeNonMember);
    if ((parsedMemberFee ?? 0) < 0 || (parsedNonMemberFee ?? 0) < 0) {
      toast.error("Entry fees cannot be negative.");
      return;
    }
    const parsedAllowance = form.handicapAllowance.trim()
      ? Number.parseFloat(form.handicapAllowance)
      : 100;
    if (Number.isNaN(parsedAllowance) || parsedAllowance < 0 || parsedAllowance > 100) {
      toast.error("Handicap allowance must be a percentage between 0 and 100.");
      return;
    }

    const parsedNumberOfRounds = form.numberOfRounds
      ? Number.parseInt(form.numberOfRounds, 10)
      : undefined;

    const normalizedSponsorLogos = form.sponsorLogos.reduce<
      Array<{ label: string; imageUrl: string }>
    >((acc, entry) => {
      const imageUrl = entry.imageUrl.trim();
      if (!imageUrl) return acc;
      acc.push({ label: entry.label.trim(), imageUrl });
      return acc;
    }, []);

    const normalizedPrizes = form.prizes.reduce<Prize[]>((acc, entry) => {
      const position = Number.parseInt(entry.position, 10);
      if (!Number.isFinite(position)) return acc;

      const prize: Prize = { position };
      const amountValue = entry.amount ? Number.parseFloat(entry.amount) : undefined;
      const prizeType = entry.prizeType.trim();

      if (prizeType) {
        prize.prizeType = prizeType;
      }

      if (amountValue !== undefined && !Number.isNaN(amountValue)) {
        prize.amount = amountValue;
      }

      acc.push(prize);
      return acc;
    }, []);

    const payload: CreateTournamentRequest = {
      name: form.name,
      description: form.description.trim() || undefined,
      tournamentType: form.tournamentType as NonNullable<Tournament["tournamentType"]>,
      format: form.format,
      scoringMode: form.scoringMode,
      status: form.status as NonNullable<Tournament["status"]>,
      startDate: form.startDate,
      endDate: form.endDate,
      registrationStartDate: form.registrationStartDate
        ? new Date(form.registrationStartDate).toISOString()
        : undefined,
      registrationEndDate: form.registrationEndDate
        ? new Date(form.registrationEndDate).toISOString()
        : undefined,
      scoringOpensAt: form.scoringOpensAt
        ? new Date(form.scoringOpensAt).toISOString()
        : undefined,
      maxParticipants: form.maxParticipants
        ? Number.parseInt(form.maxParticipants, 10)
        : undefined,
      minParticipants: form.minParticipants
        ? Number.parseInt(form.minParticipants, 10)
        : undefined,
      entryFee: form.entryFee ? Number.parseFloat(form.entryFee) : undefined,
      entryFeeMember: parsedMemberFee,
      entryFeeNonMember: parsedNonMemberFee,
      handicapAllowance: parsedAllowance,
      handicapRequired: form.handicapRequired,
      isActive: form.isActive,
      isPublic: form.isPublic,
      minHandicap: form.handicapRequired && hasMinHandicap ? parsedMinHandicap : undefined,
      maxHandicap: form.handicapRequired && hasMaxHandicap ? parsedMaxHandicap : undefined,
      numberOfRounds:
        parsedNumberOfRounds && !Number.isNaN(parsedNumberOfRounds)
          ? parsedNumberOfRounds
          : undefined,
      participationType: form.participationType as NonNullable<
        CreateTournamentRequest["participationType"]
      >,
      rules: form.rules.trim() || undefined,
      termsAndConditions: form.termsAndConditions.trim() || undefined,
      prizes: normalizedPrizes.length > 0 ? normalizedPrizes : undefined,
      sponsorships: normalizedSponsorLogos,
    };

    if (mode === "create") {
      createTournamentMutation.mutate(payload, {
        onSuccess: (result) => {
          const createdTournamentId =
            result.data && "id" in result.data ? result.data.id : undefined;
          toast.success("Tournament created");
          router.push(
            createdTournamentId
              ? withListReturn(`/tournaments/${createdTournamentId}`, tournamentListHref)
              : tournamentListHref,
          );
        },
        onError: (error: unknown) => {
          toast.error(getErrorMessage(error, "Unable to create tournament"));
        },
      });
      return;
    }

    if (!tournamentId) {
      toast.error("Unable to determine tournament to update.");
      return;
    }

    // On edit, an optional field the admin blanked out must be sent as
    // null -- leaving it undefined drops the key, and the API keeps the old
    // value.
    const clearIfBlank = <T,>(value: T | undefined): T | null =>
      value === undefined ? null : value;
    const updatePayload: UpdateTournamentRequest = {
      ...payload,
      description: clearIfBlank(payload.description),
      registrationStartDate: clearIfBlank(payload.registrationStartDate),
      registrationEndDate: clearIfBlank(payload.registrationEndDate),
      scoringOpensAt: clearIfBlank(payload.scoringOpensAt),
      maxParticipants: clearIfBlank(payload.maxParticipants),
      minParticipants: clearIfBlank(payload.minParticipants),
      entryFee: clearIfBlank(payload.entryFee),
      entryFeeMember: clearIfBlank(payload.entryFeeMember ?? undefined),
      entryFeeNonMember: clearIfBlank(payload.entryFeeNonMember ?? undefined),
      minHandicap: clearIfBlank(payload.minHandicap),
      maxHandicap: clearIfBlank(payload.maxHandicap),
      numberOfRounds: clearIfBlank(payload.numberOfRounds),
      rules: clearIfBlank(payload.rules),
      termsAndConditions: clearIfBlank(payload.termsAndConditions),
      prizes: payload.prizes ?? [],
    };

    updateTournamentMutation.mutate(updatePayload, {
      onSuccess: () => {
        toast.success("Tournament updated");
        router.replace(withListReturn(`/tournaments/${tournamentId}`, tournamentListHref));
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to update tournament"));
      },
    });
  };

  const title = mode === "create" ? "Create tournament" : "Edit tournament";
  const cancelHref = mode === "edit" && tournamentId ? withListReturn(`/tournaments/${tournamentId}`, tournamentListHref) : tournamentListHref;
  const saving = mode === "create" ? createTournamentMutation.isPending : updateTournamentMutation.isPending;
  const set = <K extends keyof TournamentFormState>(key: K, value: TournamentFormState[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));
  const iconButton =
    "inline-flex size-9 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:pointer-events-none disabled:opacity-40";

  return (
    <div className="flex w-full max-w-3xl flex-col gap-6">
      <div className="sticky top-12 z-20 flex items-center justify-between gap-3 border-b border-border bg-background py-3">
        <div className="flex min-w-0 items-center gap-2">
          <Link href={cancelHref} replace className={iconButton} aria-label="Back">
            <ArrowLeft className="size-4" />
          </Link>
          <h1 data-slot="admin-page-heading" className="truncate text-xl font-medium tracking-tight text-foreground">{title}</h1>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <AppDialogActionButton variant="ghost" onClick={() => router.replace(cancelHref)}>
            Cancel
          </AppDialogActionButton>
          {canManage ? (
            <AppDialogActionButton type="submit" form="tournament-editor-form" variant="primary" loading={saving}>
              {mode === "create" ? "Create tournament" : "Save changes"}
            </AppDialogActionButton>
          ) : null}
        </div>
      </div>

      {mode === "edit" && tournamentQuery.isLoading ? <PageStateCard message="Loading…" /> : null}
      {mode === "edit" && tournamentQuery.isError ? (
        <PageStateCard message={getErrorMessage(tournamentQuery.error, "Couldn't load the tournament")} />
      ) : null}
      {mode === "edit" && !tournamentQuery.isLoading && !tournamentQuery.isError && !tournamentQuery.data ? (
        <PageStateCard message="Tournament not found." />
      ) : null}

      {(mode === "create" || tournamentQuery.data) && (
        <form id="tournament-editor-form" onSubmit={handleSubmit}
          onInvalidCapture={(event) => {
            const group = event.target instanceof HTMLElement ? event.target.closest("details") : null;
            if (group) group.open = true;
          }}
          className="flex flex-col gap-4"
        >
          <EditorSection title="Tournament basics">
            <FormField label="Name" value={form.name} onChange={(e) => set("name", e.target.value)} required />
            <TextareaField label="Description" value={form.description} onChange={(e) => set("description", e.target.value)} />
            <div className="grid gap-4 sm:grid-cols-3">
              <SelectField
                label="Type"
                value={form.tournamentType}
                onChange={(v) => set("tournamentType", v)}
                options={[
                  { label: "Stroke play", value: "stroke_play" },
                  { label: "Match play", value: "match_play" },
                  { label: "Scramble", value: "scramble" },
                  { label: "Best ball", value: "best_ball" },
                ]}
              />
              <SelectField
                label="Format"
                value={form.format}
                onChange={(v) => set("format", v)}
                options={[
                  { label: "Team", value: "team" },
                  { label: "Pair", value: "pair" },
                  { label: "Individual", value: "individual" },
                ]}
              />
              <SelectField
                label="Scoring"
                value={form.scoringMode}
                onChange={(v) => set("scoringMode", v)}
                options={[
                  { label: "Gross", value: "gross" },
                  { label: "Net", value: "net" },
                ]}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField
                label="Status"
                value={form.status}
                onChange={(v) => set("status", v)}
                options={[
                  { label: "Draft", value: "draft" },
                  { label: "Open registration", value: "open_registration" },
                  { label: "Registration closed", value: "registration_closed" },
                  { label: "In progress", value: "in_progress" },
                  { label: "Completed", value: "completed" },
                  { label: "Cancelled", value: "cancelled" },
                ]}
              />
              <SelectField
                label="Who can play"
                value={form.participationType}
                onChange={(v) => set("participationType", v)}
                options={[
                  { label: "Members and non-members", value: "all" },
                  { label: "Members only", value: "members_only" },
                  { label: "Non-members only", value: "non_members_only" },
                ]}
              />
            </div>
          </EditorSection>

          <EditorSection title="Schedule">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                label="Starts"
                type="date"
                value={form.startDate}
                onChange={(e) => {
                  const startDate = e.target.value;
                  setForm((prev) => ({ ...prev, startDate, endDate: prev.endDate && prev.endDate < startDate ? startDate : prev.endDate }));
                }}
                required
              />
              <FormField label="Ends" type="date" value={form.endDate} onChange={(e) => set("endDate", e.target.value)} required />
              <FormField
                label="Registration opens"
                type="datetime-local"
                value={form.registrationStartDate}
                onChange={(e) => set("registrationStartDate", e.target.value)}
              />
              <FormField
                label="Registration closes"
                type="datetime-local"
                value={form.registrationEndDate}
                onChange={(e) => set("registrationEndDate", e.target.value)}
              />
              <FormField
                label="Scoring opens"
                type="datetime-local"
                value={form.scoringOpensAt}
                onChange={(e) => set("scoringOpensAt", e.target.value)}
                hint="Marshals and players can't enter scores until this time. Leave blank to open scoring immediately. Admins can always score."
              />
            </div>
          </EditorSection>

          <details className="rounded-xl border border-border bg-card">
            <summary className="cursor-pointer px-4 py-3 text-sm font-semibold">Entry fees, eligibility and visibility</summary>
            <div className="grid gap-3 border-t border-border bg-background/50 p-3">
              <EditorSection title="Entry fees and capacity">
                <div className="grid gap-4 sm:grid-cols-3">
                  <FormField label="Entry fee" type="number" value={form.entryFee} onChange={(e) => set("entryFee", e.target.value)} />
                  <FormField
                    label="Member fee"
                    type="number"
                    placeholder="Same as entry fee"
                    value={form.entryFeeMember}
                    onChange={(e) => set("entryFeeMember", e.target.value)}
                  />
                  <FormField
                    label="Non-member fee"
                    type="number"
                    placeholder="Same as entry fee"
                    value={form.entryFeeNonMember}
                    onChange={(e) => set("entryFeeNonMember", e.target.value)}
                  />
                  <FormField label="Max players" type="number" value={form.maxParticipants} onChange={(e) => set("maxParticipants", e.target.value)} />
                  <FormField label="Min players" type="number" value={form.minParticipants} onChange={(e) => set("minParticipants", e.target.value)} />
                  <FormField label="Rounds" type="number" value={form.numberOfRounds} onChange={(e) => set("numberOfRounds", e.target.value)} />
                </div>
              </EditorSection>

              <EditorSection title="Handicap" flush>
                <ToggleRow label="Handicap required" checked={form.handicapRequired} onCheckedChange={(v) => set("handicapRequired", v)} />
                <div className="grid gap-4 p-4 sm:grid-cols-3">
                  <FormField
                    label="Allowance (%)"
                    type="number"
                    placeholder="100"
                    value={form.handicapAllowance}
                    onChange={(e) => set("handicapAllowance", e.target.value)}
                  />
                  {form.handicapRequired ? (
                    <>
                      <FormField label="Minimum" type="number" step="0.1" value={form.minHandicap} onChange={(e) => set("minHandicap", e.target.value)} />
                      <FormField label="Maximum" type="number" step="0.1" value={form.maxHandicap} onChange={(e) => set("maxHandicap", e.target.value)} />
                    </>
                  ) : null}
                </div>
              </EditorSection>

              <EditorSection title="Visibility" flush>
                <ToggleRow label="Active" checked={form.isActive} onCheckedChange={(v) => set("isActive", v)} />
                <ToggleRow label="Shown to golfers" checked={form.isPublic} onCheckedChange={(v) => set("isPublic", v)} />
              </EditorSection>

            </div>
          </details>
          <details className="rounded-xl border border-border bg-card">
            <summary className="cursor-pointer px-4 py-3 text-sm font-semibold">Prizes, sponsors and rules</summary>
            <div className="grid gap-3 border-t border-border bg-background/50 p-3">
              <EditorSection
                title="Prizes"
                action={
                  <Button type="button" variant="ghost" size="sm" onClick={handleAddPrizeRow}>
                    <Plus className="size-4" /> Add
                  </Button>
                }
              >
                <div className="flex flex-col gap-2">
                  <div className="grid grid-cols-[4.5rem_minmax(0,1fr)_7rem_2.25rem] gap-2 text-xs text-muted-foreground">
                    <span>Position</span>
                    <span>Prize</span>
                    <span>Amount</span>
                  </div>
                  {form.prizes.map((prize, index) => (
                    <div key={`prize-row-${index}`} className="grid grid-cols-[4.5rem_minmax(0,1fr)_7rem_2.25rem] items-center gap-2">
                      <input
                        aria-label="Position"
                        type="number"
                        value={prize.position}
                        onChange={(e) => handlePrizeChange(index, "position", e.target.value)}
                        className={INPUT}
                      />
                      <input
                        aria-label="Prize"
                        value={prize.prizeType}
                        onChange={(e) => handlePrizeChange(index, "prizeType", e.target.value)}
                        className={INPUT}
                      />
                      <input
                        aria-label="Amount"
                        type="number"
                        step="0.01"
                        value={prize.amount}
                        onChange={(e) => handlePrizeChange(index, "amount", e.target.value)}
                        className={INPUT}
                      />
                      <button
                        type="button"
                        className={iconButton}
                        onClick={() => handleRemovePrizeRow(index)}
                        disabled={form.prizes.length === 1}
                        aria-label="Remove prize"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </EditorSection>

              <EditorSection
                title="Branding"
                action={
                  <Button type="button" variant="ghost" size="sm" onClick={handleAddSponsorLogoRow}>
                    <Plus className="size-4" /> Add logo
                  </Button>
                }
              >
                <input ref={sponsorLogoFileInputRef} type="file" accept="image/*" className="hidden" onChange={handleSponsorLogoFileSelected} />
                {form.sponsorLogos.length === 0 ? (
                  <p className="text-sm text-muted-foreground">The scoreboard shows the club logo.</p>
                ) : (
                  <div className="flex flex-col gap-3">
                    {form.sponsorLogos.map((logo, index) => {
                      const uploading = uploadSponsorLogoMutation.isPending && sponsorLogoUploadIndex === index;
                      return (
                        <div key={`sponsor-logo-row-${index}`} className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
                          <button
                            type="button"
                            onClick={() => handleTriggerSponsorLogoUpload(index)}
                            disabled={uploading}
                            className="relative flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-md border border-dashed border-border bg-muted text-muted-foreground hover:text-foreground"
                            aria-label="Upload logo"
                            title="Upload logo"
                          >
                            {uploading ? (
                              <Loader2 className="size-4 animate-spin" />
                            ) : logo.imageUrl ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img src={logo.imageUrl} alt={logo.label || "Logo"} className="size-full bg-white object-contain" />
                            ) : (
                              <ImagePlus className="size-4" />
                            )}
                          </button>
                          <input
                            aria-label="Label"
                            placeholder="Label"
                            value={logo.label}
                            onChange={(e) => handleSponsorLogoChange(index, "label", e.target.value)}
                            className={cn(INPUT, "min-w-0 flex-1 sm:max-w-40")}
                          />
                          <input
                            aria-label="Image URL"
                            placeholder="Image URL, or upload"
                            value={logo.imageUrl}
                            onChange={(e) => handleSponsorLogoChange(index, "imageUrl", e.target.value)}
                            className={cn(INPUT, "min-w-0 basis-full sm:basis-auto sm:flex-1")}
                          />
                          <div className="ml-auto flex shrink-0 items-center">
                            <button type="button" className={iconButton} onClick={() => handleMoveSponsorLogo(index, -1)} disabled={index === 0} aria-label="Move up">
                              <ArrowUp className="size-4" />
                            </button>
                            <button
                              type="button"
                              className={iconButton}
                              onClick={() => handleMoveSponsorLogo(index, 1)}
                              disabled={index === form.sponsorLogos.length - 1}
                              aria-label="Move down"
                            >
                              <ArrowDown className="size-4" />
                            </button>
                            <button type="button" className={iconButton} onClick={() => handleRemoveSponsorLogoRow(index)} aria-label="Remove logo">
                              <Trash2 className="size-4" />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </EditorSection>

              <EditorSection title="Rules">
                <TextareaField label="Rules" value={form.rules} onChange={(e) => set("rules", e.target.value)} />
                <TextareaField label="Terms & conditions" value={form.termsAndConditions} onChange={(e) => set("termsAndConditions", e.target.value)} />
              </EditorSection>

            </div>
          </details>
        </form>
      )}

    </div>
  );
}

export function TournamentDetailsPageClient({
  tournamentId,
}: {
  tournamentId: string;
}) {
  const canManage = useCanManage();
  const router = useRouter();
  const tournamentListHref = useListReturnHref("/tournaments");
  const [deleteTarget, setDeleteTarget] = useState<TournamentToDelete | null>(null);
  const detailQuery = useTournament(tournamentId);
  const registrationsQuery = useTournamentRegistrations(tournamentId);
  const roundsQuery = useTournamentRounds(tournamentId);
  const [section, setSection] = useUrlState("tab", "overview", TOURNAMENT_SECTION_VALUES);
  const [registrationRoleFilter, setRegistrationRoleFilter] = useState("all");
  const scoreboardQuery = useTournamentScoreboard(
    section === "entries" && registrationRoleFilter === "no_scores" ? tournamentId : undefined,
  );
  const scoredAccountIds = useMemo(() => {
    const ids = new Set<string>();
    // Never treat an unloaded/failed scoreboard as "nobody has scores": that
    // would make the bulk remove action delete the whole field.
    if (!scoreboardQuery.isSuccess) return ids;
    for (const row of scoreboardQuery.data ?? []) {
      const flags = row as {
        hasScore?: boolean | null;
        has_score?: boolean | null;
      };
      const holesPlayed = Number(row.holesPlayed ?? row.holes_played ?? 0);
      if (!flags.hasScore && !flags.has_score && !(holesPlayed > 0)) continue;
      const accountId =
        row.accountId ?? row.account_id ?? row.player?.accountId ?? row.player?.account_id;
      if (accountId) ids.add(String(accountId));
    }
    return ids;
  }, [scoreboardQuery.data, scoreboardQuery.isSuccess]);
  const teamsQuery = useTournamentTeams(tournamentId);
  const gameFormatsQuery = useLookup("game_formats", { isActive: true });

  const [roundForm, setRoundForm] = useState<RoundFormState>(INITIAL_ROUND_FORM);
  const [showCreateRoundDialog, setShowCreateRoundDialog] = useState(false);
  const [teamMembersDialogSearch, setTeamMembersDialogSearch] = useState("");
  const [teamMembersDialog, setTeamMembersDialog] = useState<{
    mode: "add" | "remove";
    teamId: string;
    teamName: string;
    members: TournamentTeam["members"];
  } | null>(null);
  const [teamMembersSelection, setTeamMembersSelection] = useState<string[]>([]);
  const [confirmPaymentRegistration, setConfirmPaymentRegistration] = useState<{
    id: string;
    registrationNumber?: string | null;
    tournamentId: string;
  } | null>(null);
  const [paymentReference, setPaymentReference] = useState("");
  const [permissionsRegistration, setPermissionsRegistration] =
    useState<TournamentRegistration | null>(null);
  const [registrationsPageTournamentId, setRegistrationsPageTournamentId] =
    useState(tournamentId);
  const [registrationsPageRaw, setRegistrationsPageRaw] = useState(1);
  const [registrationQuery, setRegistrationQuery] = useState("");
  const [registrationsPageSize, setRegistrationsPageSize] = useState(25);

  const createRoundMutation = useCreateTournamentRound(tournamentId);
  const updateRegistrationMutation = useUpdateRegistrationStatus();
  const addMembersMutation = useAddMembersToTeam(
    tournamentId,
    teamMembersDialog?.teamId ?? "",
  );
  const removeMembersMutation = useRemoveMembersFromTeam(
    tournamentId,
    teamMembersDialog?.teamId ?? "",
  );
  const confirmTournamentPaymentMutation = useConfirmTournamentPayment();
  const notifyRegistrantsMutation = useNotifyTournamentRegistrants();
  const { confirm, dialogProps: confirmDialogProps } = useConfirm();

  const handleSendScheduleNotifications = () => {
    confirm({
      title: "Send schedule notifications?",
      description:
        "Every confirmed player will be pushed their tee-off time and tee, and every assigned marshal their hole(s). Registrants without a login (placeholders) won't be reached.",
      confirmLabel: "Send notifications",
      tone: "primary",
      onConfirm: async () => {
        const result = await notifyRegistrantsMutation.mutateAsync({ tournamentId });
        toast.success(
          `Notifications sent — ${result.playersNotified} players, ${result.marshalsNotified} marshals` +
            (result.skipped ? ` (${result.skipped} skipped)` : ""),
        );
      },
    });
  };

  const gameFormatOptions = useMemo(
    () =>
      (gameFormatsQuery.data?.items ?? []).map((formatItem) => ({
        label: formatItem.name,
        value: formatItem.id,
      })),
    [gameFormatsQuery.data?.items],
  );

  const tournament = detailQuery.data;
  const registrationsCombined = useMemo(() => {
    if (registrationsQuery.data) return registrationsQuery.data;
    const embedded = [...(tournament?.registrations ?? []), ...(tournament?.pendingRegistrations ?? [])];
    return Array.from(new Map(embedded.map((registration) => [registration.id, registration])).values());
  }, [registrationsQuery.data, tournament?.registrations, tournament?.pendingRegistrations]);
  const noScoreRegistrations = useMemo(() => {
    if (!scoreboardQuery.isSuccess) return [];
    return registrationsCombined.filter((r) => {
      const role = registrationRole(r);
      if (role !== "player") return false;
      const accountId = r.accountId ?? r.account_id ?? "";
      return !scoredAccountIds.has(accountId);
    });
  }, [registrationsCombined, scoredAccountIds, scoreboardQuery.isSuccess]);
  const teams = useMemo(() => teamsQuery.data ?? [], [teamsQuery.data]);
  const teamNameById = useMemo(() => {
    const map = new Map<string, string>();
    teams.forEach((team) => {
      if (team.id && !map.has(team.id)) {
        map.set(team.id, team.teamName ?? "");
      }
    });
    return map;
  }, [teams]);
  const inTeamByAccountId = useMemo(() => {
    const set = new Set<string>();
    const teamNameByAccountId = new Map<string, string>();
    teams.forEach((team) => {
      const teamName = team.teamName ?? "";
      extractMemberAccountIds(team.members)
        .filter(Boolean)
        .forEach((accountId) => {
          set.add(accountId);
          if (teamName && !teamNameByAccountId.has(accountId)) {
            teamNameByAccountId.set(accountId, teamName);
          }
        });
    });
    return { accountIds: set, teamNameByAccountId };
  }, [teams]);
  const currentTeamMemberIds = useMemo(
    () =>
      new Set(
        extractMemberAccountIds(teamMembersDialog?.members).filter(Boolean),
      ),
    [teamMembersDialog?.members],
  );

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

  const availableTeamMemberOptions = useMemo(() => {
    if (!teamMembersDialog) return [];

    if (teamMembersDialog.mode === "add") {
      return registrationOptions.filter(
        (option) => !currentTeamMemberIds.has(option.value),
      );
    }

    return registrationOptions.filter((option) =>
      currentTeamMemberIds.has(option.value),
    );
  }, [currentTeamMemberIds, registrationOptions, teamMembersDialog]);

  const filteredTeamMembersDialogOptions = useMemo(() => {
    if (!teamMembersDialog) return [];
    const query = teamMembersDialogSearch.trim().toLowerCase();
    const options = availableTeamMemberOptions;
    if (!query) return options;

    return options.filter((option) => {
      const role =
        option.registration.registrationRole ??
        option.registration.registration_role ??
        "player";
      const teamName =
        option.registration.teamName ??
        (option.registration as unknown as { team_name?: string | null }).team_name ??
        "";
      const searchable = `${option.label} ${role} ${teamName}`.toLowerCase();
      return searchable.includes(query);
    });
  }, [availableTeamMemberOptions, teamMembersDialog, teamMembersDialogSearch]);

  const handleRoundSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!roundForm.gameFormatId) {
      toast.error("Select a game format before creating a round.");
      return;
    }

    const payload: CreateTournamentRoundRequest = {
      round_number: Number.parseInt(roundForm.roundNumber, 10) || 1,
      name: roundForm.name,
      start_date: roundForm.startDate,
      start_time: roundForm.startTime,
      hole_type: roundForm.holeType,
      game_format_id: roundForm.gameFormatId,
      notes: roundForm.notes || undefined,
    };

    createRoundMutation.mutate(payload, {
      onSuccess: () => {
        toast.success("Round created");
        setShowCreateRoundDialog(false);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to create round"));
      },
    });
  };

  const handleTeamMembersSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!teamMembersDialog?.teamId) return;

    if (teamMembersSelection.length === 0) {
      toast.error("Select at least one participant.");
      return;
    }

    if (teamMembersDialog.mode === "add") {
      addMembersMutation.mutate(
        { members: teamMembersSelection },
        {
          onSuccess: () => {
            toast.success("Members added to team");
            setTeamMembersDialog(null);
            setTeamMembersSelection([]);
          },
          onError: (error: unknown) => {
            toast.error(getErrorMessage(error, "Unable to add members"));
          },
        },
      );
      return;
    }

    removeMembersMutation.mutate(teamMembersSelection, {
      onSuccess: () => {
        toast.success("Members removed from team");
        setTeamMembersDialog(null);
        setTeamMembersSelection([]);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to remove members"));
      },
    });
  };

  const handleConfirmPaymentSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!confirmPaymentRegistration) return;
    if (!paymentReference.trim()) {
      toast.error("Enter a payment reference.");
      return;
    }

    confirmTournamentPaymentMutation.mutate(
      {
        paymentReference: paymentReference.trim(),
        tournamentId: confirmPaymentRegistration.tournamentId,
        registrationId: confirmPaymentRegistration.id,
      },
      {
        onSuccess: () => {
          toast.success("Tournament payment confirmed");
          setConfirmPaymentRegistration(null);
          setPaymentReference("");
        },
        onError: (error: unknown) => {
          toast.error(getErrorMessage(error, "Unable to confirm payment"));
        },
      },
    );
  };

  const accountNameById = useMemo(() => {
    const map = new Map<string, string>();
    registrationsCombined.forEach((registration) => {
      const accountId = registration.accountId ?? registration.account_id ?? "";
      if (!accountId) return;
      map.set(accountId, registrationDisplayName(registration));
    });
    return map;
  }, [registrationsCombined]);

  const filteredRegistrations = useMemo(() => {
    let byRole: TournamentRegistration[];
    if (registrationRoleFilter === "all") {
      byRole = registrationsCombined;
    } else if (registrationRoleFilter === "no_scores") {
      byRole = noScoreRegistrations;
    } else {
      byRole = registrationsCombined.filter((registration) => {
        return registrationRole(registration) === registrationRoleFilter || Boolean(registration.roles?.includes(registrationRoleFilter));
      });
    }
    // Search the full list first; paging happens after, so a match on any page is found.
    return registrationQuery.trim() ? byRole.filter((r) => registrationMatchesQuery(r, registrationQuery)) : byRole;
  }, [registrationRoleFilter, registrationsCombined, registrationQuery, noScoreRegistrations]);

  const registrationsSorted = useMemo(() => {
    const getRegistrationTime = (registration: TournamentRegistration) => {
      const time =
        registration.registeredAt ??
        registration.createdAt ??
        (registration as unknown as { registered_at?: string | null })
          .registered_at ??
        (registration as unknown as { created_at?: string | null }).created_at;
      const parsed = time ? Date.parse(time) : Number.NaN;
      return Number.isFinite(parsed) ? parsed : 0;
    };

    return filteredRegistrations
      .slice()
      .sort((left, right) => getRegistrationTime(right) - getRegistrationTime(left));
  }, [filteredRegistrations]);

  const exportFromDetails = async (kind: "players" | "marshals", format: "csv" | "pdf" = "csv") => {
    const count =
      format === "pdf"
        ? await exportRegistrationsPdf(
            registrationsCombined,
            kind,
            `tournament-${tournamentId}`,
            tournament?.name,
            teamNameById,
            tournamentLogoUrls(tournament?.sponsorships),
          )
        : exportRegistrationsCsv(registrationsCombined, kind, `tournament-${tournamentId}`, teamNameById);
    if (count === 0) toast.info(`No ${kind} to export`);
  };

  const registrationsPage =
    registrationsPageTournamentId === tournamentId ? registrationsPageRaw : 1;

  const registrationsTotalPages = useMemo(() => {
    return Math.max(
      1,
      Math.ceil(registrationsSorted.length / Math.max(1, registrationsPageSize)),
    );
  }, [registrationsPageSize, registrationsSorted.length]);

  const registrationsPageClamped = useMemo(() => {
    return Math.min(
      registrationsTotalPages,
      Math.max(1, Math.floor(registrationsPage)),
    );
  }, [registrationsPage, registrationsTotalPages]);

  const registrationsPageSlice = useMemo(() => {
    const pageSize = Math.max(1, registrationsPageSize);
    const startIndex = (registrationsPageClamped - 1) * pageSize;
    return registrationsSorted.slice(startIndex, startIndex + pageSize);
  }, [registrationsPageClamped, registrationsPageSize, registrationsSorted]);

  const roundsCombined = useMemo(() => {
    const source = roundsQuery.data ?? tournament?.rounds ?? [];
    return source.map((value, index): TournamentRound => {
      const round = value as TournamentRound;
      const roundNumber = round.roundNumber ?? round.round_number ?? index + 1;
      return {
        ...round,
        id: round.roundId ?? round.round_id ?? round.id,
        roundNumber,
        name: round.name ?? round.roundName ?? round.round_name ?? `Round ${roundNumber}`,
        startDate: round.roundDate ?? round.round_date ?? round.startDate ?? round.start_date,
      };
    });
  }, [roundsQuery.data, tournament?.rounds]);

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <DetailHeader
        back={
          <Link href={tournamentListHref} replace className="inline-flex w-fit items-center gap-2 hover:text-foreground">
            <ArrowLeft aria-hidden className="size-4" /> Tournaments
          </Link>
        }
        title={tournament?.name ?? "Tournament"}
        subtitle={tournament ? tournamentDateRange(tournament) : undefined}
        actions={tournament ? (
          <>
            <TournamentStatusBadge status={tournament.status ?? "draft"} />
            {canManage ? <Button asChild variant="outline"><Link href={withListReturn(`/tournaments/${tournamentId}/edit`, tournamentListHref)}>Edit setup</Link></Button> : null}
            {canManage ? (
              <RowMenu label="Tournament actions" actions={[{
                label: "Delete tournament",
                destructive: true,
                onSelect: () => setDeleteTarget({ id: tournamentId, name: tournament.name ?? "this tournament" }),
              }]} />
            ) : null}
          </>
        ) : undefined}
      />
      <DeleteTournamentDialog
        tournament={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onDeleted={() => router.replace(tournamentListHref)}
      />

      {detailQuery.isLoading ? <PageStateCard message="Loading tournament details…" /> : null}
      {detailQuery.isError ? (
        <PageStateCard
          message={getErrorMessage(detailQuery.error, "Unable to load tournament details.")}
        />
      ) : null}
      {!detailQuery.isLoading && !detailQuery.isError && !tournament ? (
        <PageStateCard message="Tournament not found." />
      ) : null}

      {tournament ? (
        <>
          <TabNav label="Tournament sections" tabs={TOURNAMENT_SECTIONS} value={section} onChange={setSection} />
          {section === "overview" ? (
            <>
              <Panel
                title="Tournament at a glance"
                description={[tournament.tournamentType, tournament.format, tournament.scoringMode].filter(Boolean).join(" · ").replaceAll("_", " ")}
              >
                <dl className="grid gap-y-4 px-5 py-5 sm:grid-cols-3 sm:divide-x sm:divide-border">
                  <div className="sm:pr-4"><dt className="text-sm text-muted-foreground">Registrations</dt><dd className="text-2xl font-semibold tabular-nums">{registrationsQuery.data?.length ?? tournament.registeredCount ?? registrationsCombined.length}</dd></div>
                  <div className="sm:px-4"><dt className="text-sm text-muted-foreground">Rounds scheduled</dt><dd className="text-2xl font-semibold tabular-nums">{roundsCombined.length}</dd></div>
                  <div className="min-w-0 sm:pl-4"><dt className="text-sm text-muted-foreground">Standard entry fee</dt><dd className="break-words text-2xl font-semibold tabular-nums">{formatCurrency(tournament.entryFee, tournament.currency ?? "NGN")}</dd></div>
                </dl>
              </Panel>
              {tournament.description ? <p className="max-w-3xl whitespace-pre-line text-sm text-muted-foreground">{tournament.description}</p> : null}
              <AppDialogSection collapsible defaultOpen={false} title="Tournament settings">
            <InfoGrid
              className="xl:grid-cols-3"
              rows={[
                { label: "Type", value: tournament.tournamentType ?? "—" },
                { label: "Format", value: tournament.format ?? "—" },
                {
                  label: "Status",
                  value: <TournamentStatusBadge status={tournament.status ?? "draft"} />,
                },
                {
                  label: "Date range",
                  value: `${formatDate(tournament.startDate)} – ${formatDate(
                    tournament.endDate,
                  )}`,
                },
                {
                  label: "Entry fee",
                  value:
                    tournament.entryFeeMember != null || tournament.entryFeeNonMember != null
                      ? `Members ${formatCurrency(
                          tournament.entryFeeMember ?? tournament.entryFee,
                        )} · Non-members ${formatCurrency(
                          tournament.entryFeeNonMember ?? tournament.entryFee,
                        )}`
                      : formatCurrency(tournament.entryFee),
                },
                {
                  label: "Handicap allowance",
                  value: `${tournament.handicapAllowance ?? 100}%`,
                },
                {
                  label: "Rounds planned",
                  value: tournament.numberOfRounds ?? "—",
                },
                {
                  label: "Registered count",
                  value:
                    tournament.registeredCount ??
                    (((tournament.registrations?.length ?? 0) +
                      (tournament.pendingRegistrations?.length ?? 0)) ||
                      registrationsCombined.length),
                },
                {
                  label: "Handicap required",
                  value: tournament.handicapRequired ? "Yes" : "No",
                },
                {
                  label: "Handicap window",
                  value: formatHandicapRange(
                    tournament.minHandicap,
                    tournament.maxHandicap,
                  ),
                },
                {
                  label: "Tournament code",
                  value: tournament.tournamentCode ?? "—",
                },
                {
                  label: "Registration window",
                  value: `${formatDate(tournament.registrationStartDate, "MMM d, yyyy p")} → ${formatDate(
                    tournament.registrationEndDate,
                    "MMM d, yyyy p",
                  )}`,
                },
                {
                  label: "Scoring opens",
                  value: tournament.scoringOpensAt
                    ? formatDate(tournament.scoringOpensAt, "MMM d, yyyy p")
                    : "Open now",
                },
                { label: "Currency", value: tournament.currency ?? "—" },
                { label: "Purse amount", value: formatCurrency(tournament.purseAmount) },
                {
                  label: "Holes per round",
                  value: tournament.holesPerRound ?? "—",
                },
                {
                  label: "Scoring",
                  value: [tournament.scoringType, tournament.scoringMode].filter(Boolean).join(" / ") || "—",
                },
                {
                  label: "Tee time mode",
                  value: tournament.teeTimeMode ?? "—",
                },
                {
                  label: "Cut enabled",
                  value: tournament.cutEnabled ? "Yes" : "No",
                },
                {
                  label: "Registration approval",
                  value: tournament.registrationRequiresApproval ? "Required" : "Not required",
                },
                {
                  label: "Created by",
                  value: (
                    <AccountLink accountId={tournament.createdByAccount?.id ?? tournament.createdBy}>
                      {[tournament.createdByAccount?.firstName, tournament.createdByAccount?.lastName].filter(Boolean).join(" ") ||
                        tournament.createdByAccount?.username || tournament.createdByAccount?.email ||
                        (tournament.createdBy ? "View account" : "—")}
                    </AccountLink>
                  ),
                },
              ]}
            />
          </AppDialogSection>

          {(tournament.prizes?.length ?? 0) > 0 ? (
            <AppDialogSection
              title="Prize payouts"
            >
              {renderPrizeList(tournament.prizes)}
            </AppDialogSection>
          ) : null}

          {tournament.rules || tournament.termsAndConditions ? (
            <AppDialogSection
              title="Rules & compliance"
            >
              <div className="space-y-4 text-sm text-foreground">
                {tournament.rules ? (
                  <div>
                    <p className="text-xs font-semibold text-muted-foreground">
                      Rules
                    </p>
                    <p className="whitespace-pre-line">{tournament.rules}</p>
                  </div>
                ) : null}
                {tournament.termsAndConditions ? (
                  <div>
                    <p className="text-xs font-semibold text-muted-foreground">
                      Terms & conditions
                    </p>
                    <p className="whitespace-pre-line">
                      {tournament.termsAndConditions}
                    </p>
                  </div>
                ) : null}
              </div>
            </AppDialogSection>
          ) : null}

            </>
          ) : null}

          {section === "entries" ? (
          <AppDialogSection
            title="Registrations"
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <div className="text-xs text-muted-foreground">
                  Total registrations: {filteredRegistrations.length}
                </div>
                <RegistrationsExportMenu
                  disabled={registrationsCombined.length === 0}
                  onExport={(kind, format) => void exportFromDetails(kind, format)}
                />
                {canManage ? (
                  <AppDialogActionButton
                    variant="secondary"
                    onClick={() =>
                      router.push(`/tournaments/${tournamentId}/participants/onboard`)
                    }
                  >
                    Add participants
                  </AppDialogActionButton>
                ) : null}
              </div>
            }
          >
            <RegistrationsTable
              registrations={registrationsPageSlice}
              isLoading={registrationsQuery.isLoading || (registrationRoleFilter === "no_scores" && scoreboardQuery.isLoading)}
              searchQuery={registrationQuery}
              onSearchQueryChange={(q) => {
                setRegistrationQuery(q);
                setRegistrationsPageTournamentId(tournamentId);
                setRegistrationsPageRaw(1);
              }}
              emptyMessage={
                registrationQuery.trim()
                  ? `No registration matches “${registrationQuery.trim()}”.`
                  : scoreboardQuery.isError && registrationRoleFilter === "no_scores"
                    ? "Couldn’t check who has scores."
                    : registrationsQuery.isError
                      ? "Couldn’t load registrations."
                      : "No registrations match the current filters."
              }
              teamNameById={teamNameById}
              exportName={`tournament-${tournamentId}-registrations`}
              tournamentId={tournamentId}
              tournamentName={tournament?.name}
              readOnly={!canManage}
              pagination={{
                page: registrationsPageClamped,
                pageSize: registrationsPageSize,
                total: registrationsSorted.length,
                label: "registrations",
                showPageSizeControl: true,
                onPageChange: (page) => {
                  setRegistrationsPageTournamentId(tournamentId);
                  setRegistrationsPageRaw(page);
                },
                onPageSizeChange: (size) => {
                  setRegistrationsPageSize(Math.max(1, size));
                  setRegistrationsPageTournamentId(tournamentId);
                  setRegistrationsPageRaw(1);
                },
              }}
              toolbar={
                <div className="flex flex-wrap items-center gap-2">
                  <SearchBox
                    value={registrationQuery}
                    onChange={(q) => {
                      setRegistrationQuery(q);
                      setRegistrationsPageTournamentId(tournamentId);
                      setRegistrationsPageRaw(1);
                    }}
                    placeholder="Search name, draw name, email, role…"
                  />
                  <FilterMenu
                    label="Show"
                    value={registrationRoleFilter}
                    options={ENTRY_FILTERS}
                    onChange={(value) => {
                      setRegistrationRoleFilter(value);
                      setRegistrationsPageRaw(1);
                    }}
                  />
                </div>
              }
              onSetStatus={async (rows, status, done) => {
                const results = await Promise.allSettled(
                  rows.map((r) =>
                    updateRegistrationMutation.mutateAsync({
                      registrationId: r.id,
                      payload: { status },
                      tournamentId,
                    }),
                  ),
                );
                const failed = results.filter((x) => x.status === "rejected").length;
                if (failed) toast.error(`${failed} of ${rows.length} could not be updated`);
                else toast.success(`${rows.length} registration${rows.length === 1 ? "" : "s"} updated`);
                done();
              }}
              onConfirmPayment={(registration) =>
                setConfirmPaymentRegistration({
                  id: registration.id,
                  registrationNumber: registration.registrationNumber,
                  tournamentId,
                })
              }
              onPermissions={setPermissionsRegistration}
            />
          </AppDialogSection>

          ) : null}
          {section === "draw" ? (
            <div className="grid min-w-0 gap-5">
              <Panel title="Starting times" actions={
                <>
                  <RegistrationsExportMenu disabled={!registrationsCombined.length} onExport={(kind, format) => void exportFromDetails(kind, format)} />
                  {canManage ? (
                    <AppDialogActionButton
                      variant="secondary"
                      onClick={handleSendScheduleNotifications}
                      loading={notifyRegistrantsMutation.isPending}
                      disabled={!registrationsCombined.length || registrationsQuery.isError}
                    >
                      Notify players and marshals
                    </AppDialogActionButton>
                  ) : null}
                </>
              }>
                <TournamentDraw registrations={registrationsCombined} isLoading={registrationsQuery.isLoading} />
              </Panel>
          <Panel
            title="Rounds"
            actions={
              canManage ? (
                <AppDialogActionButton
                  variant="secondary"
                  onClick={() => {
                    setRoundForm({
                      ...INITIAL_ROUND_FORM,
                      roundNumber: String(Math.max(0, ...roundsCombined.map((round) => Number(round.roundNumber ?? round.round_number ?? 0))) + 1),
                      gameFormatId: gameFormatOptions[0]?.value ?? "",
                    });
                    setShowCreateRoundDialog(true);
                  }}
                >
                  Add round
                </AppDialogActionButton>
              ) : null
            }
          >
            {renderRounds(roundsCombined)}
          </Panel>

          {tournament.format?.toLowerCase() !== "individual" || teams.length > 0 ? (
          <Panel
            title="Teams"
            actions={
              canManage ? (
                <AppDialogActionButton
                  variant="secondary"
                  onClick={() => router.push(`/tournaments/${tournamentId}/teams/new`)}
                >
                  Create team
                </AppDialogActionButton>
              ) : null
            }
          >
            {renderTeams(
              teamsQuery,
              { accountNameById, readOnly: !canManage },
              {
              onAddMembers: (team) => {
                setTeamMembersDialog({
                  mode: "add",
                  teamId: team.id ?? "",
                  teamName: team.teamName ?? "Team",
                  members: team.members ?? [],
                });
                setTeamMembersSelection([]);
              },
              onRemoveMembers: (team) => {
                setTeamMembersDialog({
                  mode: "remove",
                  teamId: team.id ?? "",
                  teamName: team.teamName ?? "Team",
                  members: team.members ?? [],
                });
                setTeamMembersSelection([]);
              },
            },
            )}
          </Panel>
          ) : null}

            </div>
          ) : null}
          {section === "scoring" ? (
            <div className="grid min-w-0 gap-5">
              <Panel title="Scoring and results" actions={
                <>
                  <Button asChild size="sm" variant="outline"><Link href={`/tournaments/${tournamentId}/scorecard`}>Round scorecards</Link></Button>
                  <Button asChild size="sm"><Link href={`/scoreboard?tournamentId=${encodeURIComponent(tournamentId)}&fullscreen=1`} target="_blank" rel="noopener noreferrer">Open scoreboard</Link></Button>
                </>
              }>
                <div className="p-4">
                  <MarshalModePanel tournamentId={tournamentId} rounds={roundsCombined} registrations={registrationsCombined} canManage={canManage} />
                </div>
              </Panel>
          <AppDialogSection collapsible defaultOpen={false} title="Missing scores">
            <MissingScoresCard tournamentId={tournamentId} />
          </AppDialogSection>

          <AppDialogSection collapsible defaultOpen={false} title="Handicap chart">
            <HandicapChartCard tournamentId={tournamentId} canManage={canManage} />
          </AppDialogSection>

            </div>
          ) : null}
        </>
      ) : null}

      <ConfirmDialog
        {...confirmDialogProps}
        busy={notifyRegistrantsMutation.isPending}
      />

      <AppFormDialog
        as="sheet"
        open={showCreateRoundDialog}
        onOpenChange={setShowCreateRoundDialog}
        title="Create tournament round"
        onSubmit={handleRoundSubmit}
        submitLabel="Create round"
        isSubmitting={createRoundMutation.isPending}
        icon="Round"
      >
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="Round number"
            type="number"
            value={roundForm.roundNumber}
            onChange={(event) =>
              setRoundForm((prev) => ({ ...prev, roundNumber: event.target.value }))
            }
            required
          />
          <FormField
            label="Round name"
            value={roundForm.name}
            onChange={(event) =>
              setRoundForm((prev) => ({ ...prev, name: event.target.value }))
            }
            required
          />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="Start date"
            type="date"
            value={roundForm.startDate}
            onChange={(event) =>
              setRoundForm((prev) => ({ ...prev, startDate: event.target.value }))
            }
            required
          />
          <FormField
            label="Start time"
            type="time"
            value={roundForm.startTime}
            step="1"
            onChange={(event) =>
              setRoundForm((prev) => {
                const value = event.target.value;
                const normalized = value.length === 5 ? `${value}:00` : value || "";
                return { ...prev, startTime: normalized };
              })
            }
            required
          />
        </div>
        <SelectField
          label="Game format"
          placeholder={
            gameFormatsQuery.isLoading ? "Loading formats…" : "Select game format"
          }
          value={roundForm.gameFormatId}
          onChange={(value) =>
            setRoundForm((prev) => ({ ...prev, gameFormatId: value }))
          }
          options={gameFormatOptions}
          disabled={gameFormatsQuery.isLoading || gameFormatsQuery.isError}
        />
        <SelectField
          label="Hole type"
          value={roundForm.holeType}
          onChange={(value) =>
            setRoundForm((prev) => ({
              ...prev,
              holeType: value as RoundFormState["holeType"],
            }))
          }
          options={[
            { label: "Full 18", value: "full_18" },
            { label: "Front 9", value: "front_9" },
            { label: "Back 9", value: "back_9" },
          ]}
        />
        <TextareaField
          label="Notes"
          value={roundForm.notes}
          onChange={(event) =>
            setRoundForm((prev) => ({ ...prev, notes: event.target.value }))
          }
        />
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={Boolean(teamMembersDialog)}
        onOpenChange={(open) => {
          if (!open) {
            setTeamMembersDialog(null);
            setTeamMembersSelection([]);
            setTeamMembersDialogSearch("");
          }
        }}
        title={
          teamMembersDialog?.mode === "add" ? "Add members to team" : "Remove members"
        }
        onSubmit={handleTeamMembersSubmit}
        submitLabel={
          teamMembersDialog?.mode === "add" ? "Add members" : "Remove members"
        }
        isSubmitting={addMembersMutation.isPending || removeMembersMutation.isPending}
        submitDisabled={!teamMembersSelection.length}
        tone={teamMembersDialog?.mode === "remove" ? "danger" : "primary"}
        icon="Members"
      >
        {availableTeamMemberOptions.length === 0 ? (
          <p className="rounded-xl border border-border bg-muted px-4 py-3 text-sm text-muted-foreground">
            No participants to choose from.
          </p>
        ) : (
          <div className="rounded-xl border border-border bg-card px-4 py-3">
            <p className="text-xs font-semibold text-muted-foreground">
              Participants
            </p>
            <div className="mt-2">
              <label className="flex flex-col gap-2">
                <span className="text-[11px] font-semibold text-muted-foreground">
                  Search
                </span>
                <input
                  value={teamMembersDialogSearch}
                  onChange={(event) => setTeamMembersDialogSearch(event.target.value)}
                  placeholder="Search name, email, role…"
                  className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </label>
            </div>
            <div className="mt-2 space-y-2">
              {filteredTeamMembersDialogOptions.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-muted px-3 py-2 text-sm text-muted-foreground">
                  No participants match your search.
                </p>
              ) : null}
              {filteredTeamMembersDialogOptions.map((option) => {
                const checked = teamMembersSelection.includes(option.value);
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
                const disabledBecauseInTeam = teamMembersDialog?.mode === "add" ? inTeam : false;
                return (
                  <label
                    key={`${teamMembersDialog?.mode}-${option.value}`}
                    className={cn(
                      "flex items-center gap-3 rounded-lg border px-2 py-1.5 text-sm transition",
                      disabledBecauseInTeam
                        ? "cursor-not-allowed border-border bg-muted text-muted-foreground"
                        : inTeam
                        ? "border-border bg-muted text-muted-foreground"
                        : checked
                        ? "border-border bg-muted text-muted-foreground"
                        : "border-transparent text-foreground hover:bg-muted",
                    )}
                  >
                    <Checkbox
                      checked={checked}
                      disabled={disabledBecauseInTeam}
                      onCheckedChange={(state) => {
                        if (disabledBecauseInTeam) return;
                        const isChecked = state === true;
                        setTeamMembersSelection((prev) =>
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
                        <RolePill role={role} subdued={checked || disabledBecauseInTeam || inTeam} />
                      </div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>
        )}
      </AppFormDialog>

      <AppFormDialog
        size="sm"
        open={Boolean(confirmPaymentRegistration)}
        onOpenChange={(open) => {
          if (!open) {
            setConfirmPaymentRegistration(null);
            setPaymentReference("");
          }
        }}
        title="Confirm tournament payment"
        onSubmit={handleConfirmPaymentSubmit}
        submitLabel="Confirm payment"
        isSubmitting={confirmTournamentPaymentMutation.isPending}
        icon="Payment"
      >
        <div className="space-y-3">
          <p className="text-sm text-foreground">
            Registration:{" "}
            <span className="font-semibold">
              {confirmPaymentRegistration?.registrationNumber ??
                confirmPaymentRegistration?.id}
            </span>
          </p>
          <FormField
            label="Payment reference"
            value={paymentReference}
            onChange={(event) => setPaymentReference(event.target.value)}
            required
          />
        </div>
      </AppFormDialog>

      <ScoringPermissionsDialog
        open={Boolean(permissionsRegistration)}
        onOpenChange={(open) => {
          if (!open) {
            setPermissionsRegistration(null);
          }
        }}
        tournamentId={tournamentId}
        registration={permissionsRegistration}
        registrations={registrationsCombined}
        teams={teams}
        holesPerRound={tournament?.holesPerRound}
      />
    </div>
  );
}

export function TournamentScorecardPageClient({
  tournamentId,
}: {
  tournamentId: string;
}) {
  const router = useRouter();
  const tournamentQuery = useTournament(tournamentId);
  const roundsQuery = useTournamentRounds(tournamentId);
  const [selectedRoundId, setSelectedRoundId] = useState("");

  const rounds = useMemo(
    () =>
      [...(roundsQuery.data ?? [])].sort(
        (left, right) =>
          (right.round_number ?? right.roundNumber ?? 0) -
          (left.round_number ?? left.roundNumber ?? 0),
      ),
    [roundsQuery.data],
  );

  const effectiveSelectedRoundId = rounds.some((round) => round.id === selectedRoundId)
    ? selectedRoundId
    : rounds[0]?.id ?? "";

  const standingsQuery = useRoundStandings({
    roundId: effectiveSelectedRoundId || null,
    enabled: Boolean(effectiveSelectedRoundId),
  });
  const roundScorecardQuery = useRoundScorecard(effectiveSelectedRoundId, {
    enabled: Boolean(effectiveSelectedRoundId),
  });

  const entries = useMemo(
    () => (standingsQuery.data ? transformRoundStandings(standingsQuery.data) : []),
    [standingsQuery.data],
  );

  const selectedRound = useMemo(
    () => rounds.find((round) => round.id === effectiveSelectedRoundId) ?? null,
    [effectiveSelectedRoundId, rounds],
  );

  const matrixScorecard = useMemo(() => {
    const rawScorecard = roundScorecardQuery.data;
    if (!rawScorecard) return null;

    return {
      id: rawScorecard.id ?? effectiveSelectedRoundId,
      name: rawScorecard.name ?? selectedRound?.name ?? "Round scorecard",
      holes:
        rawScorecard.holes?.map((hole) => ({
          id: hole.id ?? `${effectiveSelectedRoundId}-${hole.holeNumber}`,
          holeNumber: hole.holeNumber,
          par: hole.par,
          strokeIndex: hole.strokeIndex,
          metresGents: hole.yardage,
          metresLadies: hole.yardage,
          teeBoxes: [],
        })) ?? [],
    } as unknown as Scorecard;
  }, [effectiveSelectedRoundId, roundScorecardQuery.data, selectedRound?.name]);

  return (
    <div className="flex flex-col gap-6 overflow-x-hidden">
      <PageHeader
        title={tournamentQuery.data?.name ?? "Tournament scorecard"}
        actions={
          <AppDialogActionButton
            variant="secondary"
            onClick={() => router.push(`/tournaments/${tournamentId}`)}
          >
            Back to details
          </AppDialogActionButton>
        }
      />

      <AppDialogSection
        title="Round selector"
        accent
      >
        <div className="grid gap-4 lg:grid-cols-[minmax(0,320px)_1fr]">
          <SelectField
            label="Round"
            value={effectiveSelectedRoundId}
            onChange={setSelectedRoundId}
            options={rounds
              .filter((round) => Boolean(round.id))
              .map((round) => ({
                value: round.id ?? "",
                label: `Round ${round.round_number ?? round.roundNumber ?? "—"} • ${
                  round.roundName ?? round.round_name ?? round.name ?? "—"
                }`,
              }))}
            placeholder={roundsQuery.isLoading ? "Loading rounds…" : "Select round"}
            disabled={roundsQuery.isLoading || rounds.length === 0}
          />
          <div className="grid gap-3 sm:grid-cols-3">
            <SummaryPill label="Players" value={String(entries.length)} />
          </div>
        </div>
      </AppDialogSection>

      {!effectiveSelectedRoundId && !roundsQuery.isLoading ? (
        <PageStateCard message="No rounds yet." />
      ) : null}

      {effectiveSelectedRoundId ? (
        <div className="space-y-6">
          <AppDialogSection
            title="Round summary"
                      >
            <InfoGrid
              className="xl:grid-cols-3"
              rows={[
                {
                  label: "Round",
                  value: selectedRound?.name ?? "—",
                },
                {
                  label: "Number",
                  value:
                    selectedRound?.round_number ?? selectedRound?.roundNumber ?? "—",
                },
                {
                  label: "Start",
                  value: formatDate(
                    selectedRound?.start_date ?? selectedRound?.startDate,
                    "MMM d, yyyy",
                  ),
                },
                {
                  label: "Time",
                  value: selectedRound?.start_time ?? selectedRound?.startTime ?? "—",
                },
                {
                  label: "Hole type",
                  value:
                    (
                      selectedRound?.hole_type ??
                      selectedRound?.holeType ??
                      roundScorecardQuery.data?.holeType ??
                      "—"
                    ).replaceAll("_", " "),
                },
                {
                  label: "Players",
                  value: entries.length,
                },
              ]}
            />
          </AppDialogSection>

          {standingsQuery.isLoading || roundScorecardQuery.isLoading ? (
            <PageStateCard message="Loading scorecard…" />
          ) : null}

          {!standingsQuery.isLoading && !roundScorecardQuery.isLoading && matrixScorecard ? (
            <div className="rounded-lg border border-border bg-card p-4">
              <div className="mb-4 flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
                <div>
                  <p className="text-sm font-semibold text-foreground">
                    Maximized scorecard
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Every player, one after another.
                  </p>
                </div>
                <Link
                  href={`/tournaments/${tournamentId}?tab=scoring`}
                  className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:text-foreground"
                >
                  <ArrowLeft className="h-4 w-4" />
                  Return to tournament details
                </Link>
              </div>

              <div className="max-h-[calc(100vh-18rem)] overflow-y-auto overflow-x-hidden pr-1">
                <ScorecardMatrix
                  scorecard={matrixScorecard}
                  entries={entries}
                  holeType={
                    (selectedRound?.hole_type ??
                      selectedRound?.holeType ??
                      roundScorecardQuery.data?.holeType ??
                      null) as "front_9" | "back_9" | "full_18" | null
                  }
                  title="Tournament scorecard"
                  playersPerGrid={15}
                />
              </div>
            </div>
          ) : null}

          {!standingsQuery.isLoading &&
          !roundScorecardQuery.isLoading &&
          !matrixScorecard ? (
            <PageStateCard message="This round has no scorecard." />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return <DetailHeader title={title} subtitle={description} actions={actions} />;
}

const INPUT =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

function EditorSection({
  title,
  action,
  flush,
  children,
}: {
  title: string;
  action?: ReactNode;
  flush?: boolean;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-border bg-card">
      <header className="flex min-h-12 items-center justify-between gap-3 border-b border-border px-4 py-2">
        <h2 className="text-sm font-semibold text-foreground">{title}</h2>
        {action}
      </header>
      <div className={flush ? "divide-y divide-border" : "flex flex-col gap-4 p-4"}>{children}</div>
    </section>
  );
}

function ToggleRow({
  label,
  checked,
  onCheckedChange,
}: {
  label: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-4 px-4 py-3 text-sm text-foreground">
      {label}
      <Switch checked={checked} onCheckedChange={onCheckedChange} />
    </label>
  );
}

function SummaryPill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-muted px-4 py-3">
      <p className="text-[11px] font-semibold text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold text-foreground">{value}</p>
    </div>
  );
}

function PageStateCard({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-dashed border-border bg-background px-6 py-16 text-center text-sm font-medium text-foreground">
      {message}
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
        ? "border-blue-700/25 bg-blue-50 text-blue-700"
        : "border-primary/15 bg-card text-foreground";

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

type FormFieldProps = {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  type?: React.HTMLInputTypeAttribute;
  required?: boolean;
  step?: string;
  placeholder?: string;
  hint?: string;
};

function FormField({
  label,
  value,
  onChange,
  type = "text",
  required,
  step,
  placeholder,
  hint,
}: FormFieldProps) {
  return (
    <label className="flex min-w-0 flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">
        {label}
      </span>
      <input
        value={value}
        onChange={onChange}
        type={type}
        required={required}
        step={step}
        placeholder={placeholder}
        className={INPUT}
      />
      {hint ? (
        <span className="text-[11px] leading-snug text-muted-foreground/80">
          {hint}
        </span>
      ) : null}
    </label>
  );
}

function TextareaField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">
        {label}
      </span>
      <textarea
        value={value}
        onChange={onChange}
        rows={3}
        className={cn(INPUT, "h-auto py-2")}
      />
    </label>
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
    <label className="flex min-w-0 flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">
        {label}
      </span>
      <Select value={value} onValueChange={onChange} disabled={disabled}>
        <SelectTrigger
          disabled={disabled}
          className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
        >
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground ">
          {options.length > 0 ? (
            options.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))
          ) : (
            <div className="px-3 py-2 text-xs text-muted-foreground">
              No options available
            </div>
          )}
        </SelectContent>
      </Select>
    </label>
  );
}

type RoundRow = { key: string; number: number | string; name: string; when: string; holeType: string; state: string; notes: string };

function renderRounds(rounds: Array<TournamentRound | Record<string, unknown>>) {
  if (!rounds.length) {
    return <p className="p-4 text-sm text-muted-foreground">No rounds scheduled yet.</p>;
  }

  const rows: RoundRow[] = rounds
    .map((round) => {
      const record = round as unknown as Record<string, unknown>;
      const number = (record.roundNumber ?? record.round_number ?? "—") as number | string;
      const holeTypeRaw = (record.hole_type ?? record.holeType ?? "—") as unknown;
      const startDate = (record.roundDate ?? record.round_date ?? record.start_date ?? record.startDate) as string | undefined;
      const startTime = (record.start_time ?? record.startTime ?? "—") as string;
      const isComplete = (record.isComplete ?? record.is_complete ?? null) as boolean | null;
      const isFinal = (record.isFinalRound ?? record.is_final_round ?? false) as boolean;
      return {
        key: String(record.id ?? record.roundId ?? `${number}`),
        number,
        name: String(record.roundName ?? record.round_name ?? record.name ?? "Round") + (isFinal ? " (final)" : ""),
        when: `${formatDate(startDate, "MMM d, yyyy")} at ${startTime}`,
        holeType: typeof holeTypeRaw === "string" ? holeTypeRaw.replaceAll("_", " ") : "—",
        state: typeof isComplete === "boolean" ? (isComplete ? "Complete" : "In progress") : "—",
        notes: record.notes ? String(record.notes) : "",
      };
    })
    .sort((l, r) => Number(l.number) - Number(r.number));

  const columns: ColumnDef<RoundRow, unknown>[] = [
    { id: "number", header: "Round", cell: ({ row }) => <span className="font-semibold">{row.original.number}</span> },
    { id: "name", header: "Name", cell: ({ row }) => row.original.name },
    { id: "when", header: "Starts", cell: ({ row }) => <span className="whitespace-nowrap">{row.original.when}</span> },
    { id: "holes", header: "Holes", cell: ({ row }) => <span className="capitalize">{row.original.holeType}</span> },
    { id: "state", header: "Status", cell: ({ row }) => row.original.state },
    { id: "notes", header: "Notes", cell: ({ row }) => <span className="text-xs text-muted-foreground">{row.original.notes || "—"}</span> },
  ];
  return <AppDataTable<RoundRow> data={rows} columns={columns} localSearch pdf={{ title: "Rounds" }} selection={{ getRowId: (r) => r.key, exportName: "tournament-rounds" }} />;
}

type TeamRow = { team: TournamentTeam; id: string; name: string; members: Array<{ accountId?: string; name: string }> };

function renderTeams(
  teamsQuery: ReturnType<typeof useTournamentTeams>,
  options: {
    accountNameById?: Map<string, string>;
    readOnly?: boolean;
  },
  {
    onAddMembers,
    onRemoveMembers,
  }: {
    onAddMembers: (team: TournamentTeam) => void;
    onRemoveMembers: (team: TournamentTeam) => void;
  },
) {
  if (teamsQuery.isLoading) {
    return <p className="text-sm text-foreground">Loading teams…</p>;
  }

  const teams = teamsQuery.data ?? [];
  if (!teams.length) {
    return <p className="p-4 text-sm text-muted-foreground">No teams yet.</p>;
  }

  const rows: TeamRow[] = teams.map((team, index) => ({
    team,
    id: team.id ?? `${team.teamName ?? "team"}-${index}`,
    name: team.teamName ?? "Unnamed team",
    members: (team.members ?? []).map((member) => typeof member === "string"
      ? { accountId: member, name: options.accountNameById?.get(member) ?? "Unnamed member" }
      : {
        accountId: member.accountId,
        name: [member.firstName, member.lastName].filter(Boolean).join(" ").trim() || "Unnamed member",
      }),
  }));

  const columns: ColumnDef<TeamRow, unknown>[] = [
    { id: "name", header: "Team", cell: ({ row }) => <span className="font-semibold">{row.original.name}</span> },
    {
      id: "count",
      header: "Members",
      meta: { align: "right" },
      cell: ({ row }) => row.original.team.members?.length ?? 0,
    },
    {
      id: "names",
      header: "Players",
      cell: ({ row }) => (
        <span className="text-xs text-muted-foreground">
          {row.original.members.length ? row.original.members.map((member, index) => (
            <span key={member.accountId ?? index}>{index ? ", " : ""}<AccountLink accountId={member.accountId}>{member.name}</AccountLink></span>
          )) : "—"}
        </span>
      ),
    },
  ];
  if (!options.readOnly) {
    columns.push({
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-1">
          <AppDialogActionButton variant="ghost" onClick={() => onAddMembers(row.original.team)}>
            Add members
          </AppDialogActionButton>
          <AppDialogActionButton
            variant="ghost"
            onClick={() => onRemoveMembers(row.original.team)}
            disabled={!row.original.team.members || row.original.team.members.length === 0}
          >
            Remove members
          </AppDialogActionButton>
        </div>
      ),
    });
  }
  return <AppDataTable<TeamRow> data={rows} columns={columns} localSearch pdf={{ title: "Teams" }} selection={{ getRowId: (r) => r.id, exportName: "tournament-teams", exportRow: (r) => ({ Team: r.name, Members: r.team.members?.length ?? 0, Players: r.members }) }} />;
}

function renderPrizeList(prizes?: Prize[]) {
  if (!prizes || prizes.length === 0) {
    return <p className="text-sm text-foreground">No prizes configured.</p>;
  }

  return (
    <ul className="space-y-2">
      {prizes.map((prize, index) => (
        <li
          key={prize.position ?? index}
          className="flex items-center justify-between rounded-xl border border-border bg-card px-3 py-2 text-sm text-foreground"
        >
          <span className="font-semibold">
            #{prize.position ?? index + 1}{" "}
            {prize.prizeType ? `• ${prize.prizeType}` : ""}
          </span>
          <span className="text-muted-foreground">
            {typeof prize.amount === "number" ? formatCurrency(prize.amount) : "—"}
          </span>
        </li>
      ))}
    </ul>
  );
}

function registrationDisplayName(registration: TournamentRegistration) {
  const registrationName =
    registration.username ??
    [registration.firstName, registration.lastName].filter(Boolean).join(" ").trim();

  return (
    registrationName ||
    registration.email ||
    registration.tybid ||
    registration.accountId ||
    registration.account_id ||
    "Unnamed account"
  );
}

function extractMemberAccountIds(
  members: TournamentTeam["members"] | undefined,
): string[] {
  if (!members) return [];
  return members.flatMap((member) => {
    if (typeof member === "string") return [member];
    return member.accountId ? [member.accountId] : [];
  });
}

function formatDate(value?: string | null, pattern = "MMM d, yyyy") {
  return formatDateSafe(value, pattern);
}

function formatCurrency(amount?: number | null, currency = "NGN") {
  return formatCurrencySafe(amount, currency);
}

function formatHandicapRange(min?: number | null, max?: number | null) {
  const hasMin = typeof min === "number" && !Number.isNaN(min);
  const hasMax = typeof max === "number" && !Number.isNaN(max);

  if (!hasMin && !hasMax) return "—";
  if (hasMin && hasMax) return `${min} – ${max}`;
  if (hasMin) return `>= ${min}`;
  return `<= ${max}`;
}

function tournamentDateRange(tournament: Tournament) {
  const { startDate, endDate } = tournament;
  if (!startDate && !endDate) return undefined;
  if (!endDate || startDate === endDate) return formatDate(startDate);
  if (!startDate) return formatDate(endDate);
  return `${formatDate(startDate)} – ${formatDate(endDate)}`;
}

type DrawRow = { id: string; accountId?: string; player: string; tee: string };

const DRAW_COLUMNS: ColumnDef<DrawRow>[] = [
  { header: "Tee time / position", accessorKey: "tee" },
  { header: "Player", accessorKey: "player", cell: ({ row }) => <AccountLink accountId={row.original.accountId}>{row.original.player}</AccountLink> },
];

function teeMinutes(value: string) {
  const match = value.match(/^(\d{1,2}):(\d{2})(?::\d{2})?\s*([AP]M)?/i);
  if (!match) return Number.POSITIVE_INFINITY;
  const [, hours, minutes, meridiem] = match;
  return (meridiem ? Number(hours) % 12 + (meridiem.toLowerCase() === "pm" ? 12 : 0) : Number(hours)) * 60 + Number(minutes);
}

function TournamentDraw({ registrations, isLoading }: { registrations: TournamentRegistration[]; isLoading: boolean }) {
  const rows = registrations.flatMap((entry) => {
    if (registrationRole(entry) !== "player" || !registrationTeeTime(entry)) return [];
    const tee = teeLabel(entry);
    return [{ id: entry.id, accountId: entry.accountId ?? entry.account_id, player: registrationDrawName(entry) || registrationName(entry), tee }];
  }).sort((a, b) => teeMinutes(a.tee) - teeMinutes(b.tee) || a.tee.localeCompare(b.tee, undefined, { numeric: true }));
  return <AppDataTable
    data={rows}
    columns={DRAW_COLUMNS}
    isLoading={isLoading}
    localSearch={{ placeholder: "Search the draw" }}
    emptyState={{ title: "No starting times assigned" }}
  />;
}
