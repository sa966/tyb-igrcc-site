"use client";
import Link from "next/link";
import { PageTitle, StatusDot } from "@/components/ops/page-kit";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { Button } from "@/components/ui/button";
import { AppDropdown, AppDropdownContent, AppDropdownItem, AppDropdownTrigger } from "@/components/ui/app-dropdown";
import { ChevronDown, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { updateTeeTime } from "@/api/agents/tee-times";
import { canAccessRoute } from "@/lib/roles";
import { useCanManage, useMyAccess } from "@/hooks/use-access";
import { useEffect, useMemo, useState, useId } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { addDays, format, isMatch } from "date-fns";
import { toast } from "sonner";

import { AppDataTable } from "@/components/ui/app-table";
import {
  AppDetailDialog,
  AppDialogActionButton,
  AppFormDialog,
} from "@/components/ui/app-dialog";
import { formatCurrencySafe } from "@/lib/currency";
import { StatusBadge } from "@/components/ui/status-badge";
import { InfoGrid } from "@/components/ui/info-grid";
import { FilterSelect } from "@/components/ui/filter-select";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  teeTimeRequestSchema,
  WEEKDAY_KEYS,
  type ApplyClosureRequest,
  type BulkTeeTimePricingRequest,
  type BulkTeeTimePricingResult,
  type ClosureSummary,
  type GenerateTeeTimesRequest,
  type TeeTime,
  type TeeTimeRequest,
  type WeekdayKey,
} from "@/api/schemas/tee-times.schema";
import {
  useApplyClosure,
  useBulkUpdateTeeTimePricing,
  useCreateTeeTime,
  useGenerateTeeTimes,
  useTeeTime,
  useTeeTimes,
  useUpdateTeeTime,
} from "@/hooks/api/use-tee-times";
import { getErrorMessage } from "@/lib/errors";

type TeeTimeFormState = {
  teeDate: string;
  teeTime: string;
  durationMinutes: string;
  timeSlot: "" | "morning" | "afternoon" | "evening";
  maxPlayers: string;
  memberBasePrice: string;
  nonMemberBasePrice: string;
  discountPercentage: string;
  finalPrice: string;
  availability: "open" | "closed" | "cancelled";
  cancellationReason: string;
  notes: string;
  womenOnly: boolean;
  bandLabel: string;
};

type BulkPricingFormState = {
  startDate: string;
  endDate: string;
  startTime: string;
  endTime: string;
  weekdays: WeekdayKey[];
  memberPrice: string;
  nonMemberPrice: string;
  womenOnly: "unchanged" | "on" | "off";
  label: string;
};

const INITIAL_BULK_PRICING_FORM: BulkPricingFormState = {
  startDate: "",
  endDate: "",
  startTime: "05:30",
  endTime: "17:30",
  weekdays: [...WEEKDAY_KEYS],
  memberPrice: "",
  nonMemberPrice: "",
  womenOnly: "unchanged",
  label: "",
};

type ClosureFormState = {
  mode: "weekday" | "range";
  weekday: NonNullable<ApplyClosureRequest["weekday"]>;
  startDate: string;
  endDate: string;
  reason: string;
};

const INITIAL_CLOSURE_FORM: ClosureFormState = {
  mode: "weekday",
  weekday: "monday",
  startDate: "",
  endDate: "",
  reason: "",
};

function closureToast(summary: ClosureSummary | undefined | null): string {
  if (!summary) return "";
  if (summary.error) return ` Bookings could not be processed automatically: ${summary.error}`;
  const cancelled = summary.bookings_cancelled ?? 0;
  const refunded = summary.bookings_refunded ?? 0;
  const failures = summary.failures?.length ?? 0;
  const total = formatCurrencySafe(summary.refunded_total ?? 0);
  return ` ${cancelled} booking(s) cancelled, ${refunded} refunded to wallets (${total}).${
    failures ? ` ${failures} need attention — staff were notified.` : ""
  }`;
}

type GenerateFormState = {
  startDate: string;
  startTime: string;
  endDate: string;
  endTime: string;
  timeIntervalMinutes: string;
  memberBasePrice: string;
  nonMemberBasePrice: string;
  discountPercentage: string;
  notes: string;
};

const INITIAL_TEE_TIME_FORM: TeeTimeFormState = {
  teeDate: "",
  teeTime: "",
  durationMinutes: "15",
  timeSlot: "",
  maxPlayers: "4",
  memberBasePrice: "1000",
  nonMemberBasePrice: "10000",
  discountPercentage: "",
  finalPrice: "",
  availability: "open",
  cancellationReason: "",
  notes: "",
  womenOnly: false,
  bandLabel: "",
};

const INITIAL_GENERATE_FORM: GenerateFormState = {
  startDate: "",
  startTime: "06:00",
  endDate: "",
  endTime: "18:00",
  timeIntervalMinutes: "15",
  memberBasePrice: "1000",
  nonMemberBasePrice: "10000",
  discountPercentage: "",
  notes: "",
};

const CLUB_DATE = new Intl.DateTimeFormat("sv-SE", { timeZone: "Africa/Lagos" });
const SCHEDULE_STATUSES = ["all", "open", "booked", "closed"] as const;
type ScheduleStatus = (typeof SCHEDULE_STATUSES)[number];

function slotStatus(teeTime: TeeTime): Exclude<ScheduleStatus, "all"> {
  if (teeTime.isCancelled || teeTime.courseClosed) return "closed";
  if (teeTime.maxPlayers > 0 && (teeTime.currentPlayers ?? 0) >= teeTime.maxPlayers) return "booked";
  return teeTime.isAvailable ? "open" : "closed";
}

function SlotStatus({ teeTime }: { teeTime: TeeTime }) {
  const status = slotStatus(teeTime);
  return (
    <div className="grid gap-1">
      <StatusDot tone={status === "open" ? "good" : status === "booked" ? "info" : "muted"} className="w-fit">
        {status === "open" ? "Open" : status === "booked" ? "Booked" : "Closed"}
      </StatusDot>
      {teeTime.isCancelled || teeTime.courseClosed ? (
        <span className="text-xs text-muted-foreground">{teeTime.isCancelled ? "Cancelled" : "Course closed"}</span>
      ) : null}
    </div>
  );
}

type DialogMode = "view" | "edit" | "create" | "generate" | "closure" | "bulkPricing" | null;

export const TeeTimesClient = () => {
  const canManage = useCanManage();
  const { data: access } = useMyAccess();
  const canOpenStarter = canAccessRoute(access, "/starter");
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 50);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const [debouncedSearch, setDebouncedSearch] = useState(searchTerm.trim());
  const today = CLUB_DATE.format(new Date());
  const [requestedDate, setRequestedDate] = useUrlState("date", today);
  const date = isMatch(requestedDate, "yyyy-MM-dd") ? requestedDate : today;
  const [statusFilter, setStatusFilter] = useUrlState<ScheduleStatus>("status", "all", SCHEDULE_STATUSES);
  const [timeSlotFilter, setTimeSlotFilter] = useUrlState("slot", "all", ["all", "morning", "afternoon", "evening"]);
  const [dialogMode, setDialogMode] = useState<DialogMode>(null);
  const [selectedTeeTime, setSelectedTeeTime] = useState<TeeTime | null>(null);
  const [formState, setFormState] = useState<TeeTimeFormState>(INITIAL_TEE_TIME_FORM);
  const [formError, setFormError] = useState("");
  const [generateState, setGenerateState] =
    useState<GenerateFormState>(INITIAL_GENERATE_FORM);
  const [closureState, setClosureState] = useState<ClosureFormState>(INITIAL_CLOSURE_FORM);
  /** Date-range closure awaiting the typed "CLOSE" confirmation. There's
   *  no endpoint to count the affected bookings ahead of time, so the
   *  second step restates the range and requires the word instead. */
  const [closureConfirm, setClosureConfirm] = useState<ApplyClosureRequest | null>(null);
  const [closureConfirmText, setClosureConfirmText] = useState("");
  const [bulkState, setBulkState] = useState<BulkPricingFormState>(INITIAL_BULK_PRICING_FORM);
  /** Dry-run result for the payload in `bulkPreview.payload`; editing the
   *  form clears it so the confirm always matches what was counted. */
  const [bulkPreview, setBulkPreview] = useState<{
    payload: BulkTeeTimePricingRequest;
    result: BulkTeeTimePricingResult;
  } | null>(null);
  const [bulkDone, setBulkDone] = useState<BulkTeeTimePricingResult | null>(null);

  useEffect(() => {
    const timeout = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim().slice(0, 100));
    }, 300);

    return () => clearTimeout(timeout);
  }, [searchTerm]);

  const selectDate = (value: string) => {
    setRequestedDate(value || today);
    setPage(1);
  };

  const moveDate = (offset: number) => {
    selectDate(format(addDays(new Date(`${date}T12:00:00`), offset), "yyyy-MM-dd"));
  };

  const teeTimesQuery = useTeeTimes({
    page,
    pageSize: Math.min(pageSize, 100),
    scheduleDate: date,
    scheduleStatus: statusFilter,
    scheduleSearch: debouncedSearch || undefined,
    timeSlot: timeSlotFilter === "all" ? undefined : timeSlotFilter as TeeTimeRequest["timeSlot"],
  });
  const displayedTeeTimes = teeTimesQuery.data?.items ?? [];

  const createMutation = useCreateTeeTime();
  const updateMutation = useUpdateTeeTime(selectedTeeTime?.id ?? "");
  const generateMutation = useGenerateTeeTimes();
  const applyClosureMutation = useApplyClosure();
  const bulkPricingMutation = useBulkUpdateTeeTimePricing();
  const detailQuery = useTeeTime(dialogMode === "view" ? selectedTeeTime?.id : undefined);

  useEffect(() => {
    if (dialogMode === "generate") {
      setGenerateState(INITIAL_GENERATE_FORM);
    }

    if (dialogMode === "closure") {
      setClosureState(INITIAL_CLOSURE_FORM);
    }

    if (dialogMode === "bulkPricing") {
      setBulkState(INITIAL_BULK_PRICING_FORM);
      setBulkPreview(null);
      setBulkDone(null);
    }
  }, [dialogMode, selectedTeeTime]);

  const openSlot = (teeTime: TeeTime, mode: "view" | "edit") => {
    setSelectedTeeTime(teeTime);
    if (mode === "edit") setFormState(teeTimeForm(teeTime));
    setFormError("");
    setDialogMode(mode);
  };

  const columns = useMemo<ColumnDef<TeeTime>[]>(() => [
    {
      id: "schedule",
      header: "Time",
      cell: ({ row }) => (
        <div className="grid justify-items-start gap-1">
          <button
            type="button"
            className="golf-arrival-time rounded-sm text-left hover:underline"
            onClick={(event) => {
              event.stopPropagation();
              openSlot(row.original, "view");
            }}
          >
            {normalizeTimeInput(row.original.teeTime) || "—"}
          </button>
          <TeeTimeBandBadges teeTime={row.original} />
        </div>
      ),
    },
    {
      id: "status",
      header: "Status",
      cell: ({ row }) => <SlotStatus teeTime={row.original} />,
    },
    {
      id: "capacity",
      header: "Capacity",
      cell: ({ row }) => {
        const { currentPlayers = 0, maxPlayers } = row.original;
        const status = slotStatus(row.original);
        return (
          <div className="golf-capacity">
            <span className="tabular-nums">{currentPlayers} / {maxPlayers} booked</span>
            {maxPlayers > 0 ? (
              <meter aria-label="Seats booked" min={0} max={maxPlayers} value={currentPlayers} />
            ) : null}
            {status === "open" ? <span className="text-xs text-muted-foreground">{maxPlayers - currentPlayers} free</span> : null}
          </div>
        );
      },
    },
    {
      id: "pricing",
      header: () => <span className="golf-tee-prices">Prices</span>,
      cell: ({ row }) => (
        <div className="golf-tee-prices grid text-xs">
          <span>Members: {formatCurrency(row.original.memberBasePrice)}</span>
          <span className="text-muted-foreground">Guests: {formatCurrency(row.original.nonMemberBasePrice)}</span>
        </div>
      ),
    },
    {
      id: "actions",
      header: "",
      enableSorting: false,
      cell: ({ row }) => canManage ? (
        <Button
          size="sm"
          variant="ghost"
          aria-label={`Edit ${normalizeTimeInput(row.original.teeTime)} tee time`}
          onClick={(event) => {
            event.stopPropagation();
            openSlot(row.original, "edit");
          }}
        >
          Edit
        </Button>
      ) : null,
    },
  ], [canManage]);

  const detailSections = useMemo(() => {
    if (!detailQuery.data && !selectedTeeTime) return [];
    const teeTime = detailQuery.data ?? selectedTeeTime;
    if (!teeTime) return [];

    const schedule = composeDateTime(teeTime.teeDate ?? "", teeTime.teeTime ?? "");

    return [
      {
        title: "Schedule details",
        content: (
          <InfoGrid
            rows={[
              {
                label: "Date",
                value: schedule ? format(schedule, "EEEE, MMM d yyyy") : "—",
              },
              {
                label: "Time",
                value: schedule ? format(schedule, "h:mmaaa") : "—",
              },
              {
                label: "Duration",
                value: `${teeTime.durationMinutes ?? 0} minutes`,
              },
              {
                label: "Time slot",
                value: capitalize(teeTime.timeSlot ?? "—"),
              },
              {
                label: "Band",
                value: teeTime.bandLabel || "—",
              },
              {
                label: "Women only",
                value: teeTime.womenOnly ? "Yes" : "No",
              },
            ]}
          />
        ),
        accent: true,
      },
      {
        title: "Capacity & pricing",
        content: (
          <InfoGrid
            rows={[
              {
                label: "Capacity",
                value: `${teeTime.currentPlayers ?? 0}/${teeTime.maxPlayers ?? 0} players`,
              },
              {
                label: "Member price",
                value: formatCurrency(teeTime.memberBasePrice),
              },
              {
                label: "Guest price",
                value: formatCurrency(teeTime.nonMemberBasePrice),
              },
              {
                label: "Discount",
                value:
                  teeTime.discountPercentage !== undefined &&
                  teeTime.discountPercentage !== null
                    ? `${teeTime.discountPercentage}%`
                    : "—",
              },
            ]}
          />
        ),
      },
      {
        title: "Booking status",
        content: (
          <div className="flex flex-wrap items-center gap-3">
            <SlotStatus teeTime={teeTime} />
            <TeeTimeBandBadges teeTime={teeTime} />
            <p className="text-sm text-foreground">
              {teeTime.notes ?? "No operator notes were provided."}
            </p>
          </div>
        ),
      },
    ];
  }, [detailQuery.data, selectedTeeTime]);

  const isViewOpen = dialogMode === "view" && Boolean(selectedTeeTime);
  const isEditOpen = dialogMode === "edit";
  const isCreateOpen = dialogMode === "create";
  const isGenerateOpen = dialogMode === "generate";

  const handleClose = () => {
    setDialogMode(null);
    setSelectedTeeTime(null);
    setFormState(INITIAL_TEE_TIME_FORM);
    setFormError("");
  };

  const submitTeeTimeForm = (
    mode: "create" | "edit",
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();

    const candidate = teeTimePayload(formState);
    const validated = teeTimeRequestSchema.safeParse(candidate);
    if (!validated.success) {
      setFormError("Check the date, time, capacity and prices before saving.");
      return;
    }
    if (selectedTeeTime && validated.data.maxPlayers < (selectedTeeTime.currentPlayers ?? 0)) {
      setFormError("Capacity can’t be lower than the number of players already booked.");
      return;
    }
    setFormError("");
    const payload = validated.data;
    const cancellingSlot = formState.availability === "cancelled" && !selectedTeeTime?.isCancelled;

    if (mode === "create") {
      createMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Tee time created");
          selectDate(payload.teeDate);
          setStatusFilter("all");
          setTimeSlotFilter("all");
          setSearchTerm("");
          handleClose();
        },
        onError: (error: unknown) => {
          setFormError(getErrorMessage(error, "Unable to create tee time"));
        },
      });
    } else if (mode === "edit" && selectedTeeTime?.id) {
      const before = teeTimePayload(teeTimeForm(selectedTeeTime));
      const changes: Partial<TeeTimeRequest> = Object.fromEntries(
        Object.entries(payload).filter(([key, value]) => before[key as keyof TeeTimeRequest] !== value),
      );
      if (!Object.keys(changes).length) {
        handleClose();
        return;
      }
      updateMutation.mutate(changes, {
        onSuccess: (response) => {
          toast.success(
            cancellingSlot
              ? `Tee time cancelled.${closureToast(response.closure)}`
              : "Tee time updated",
          );
          if (changes.teeDate) selectDate(changes.teeDate);
          handleClose();
        },
        onError: (error: unknown) => {
          setFormError(getErrorMessage(error, "Unable to update tee time"));
        },
      });
    }
  };

  const submitClosureForm = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const payload: ApplyClosureRequest =
      closureState.mode === "weekday"
        ? { weekday: closureState.weekday, reason: closureState.reason.trim() || undefined }
        : {
            start_date: closureState.startDate,
            end_date: closureState.endDate || closureState.startDate,
            reason: closureState.reason.trim() || undefined,
          };
    if (closureState.mode === "range" && !closureState.startDate) {
      toast.error("Pick the first closed date");
      return;
    }
    if (closureState.mode === "range") {
      if (payload.end_date && payload.start_date && payload.end_date < payload.start_date) {
        toast.error("The end date is before the start date");
        return;
      }
      setClosureConfirmText("");
      setClosureConfirm(payload);
      return;
    }
    runClosure(payload);
  };

  const submitClosureConfirm = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!closureConfirm) return;
    if (closureConfirmText.trim() !== "CLOSE") {
      toast.error('Type CLOSE to confirm');
      return;
    }
    runClosure(closureConfirm);
  };

  const runClosure = (payload: ApplyClosureRequest) => {
    applyClosureMutation.mutate(payload, {
      onSuccess: (response) => {
        toast.success(`Closure applied.${closureToast(response.data)}`);
        setClosureConfirm(null);
        setClosureConfirmText("");
        handleClose();
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to apply the closure"));
      },
    });
  };

  const buildBulkPayload = (): BulkTeeTimePricingRequest | null => {
    const s = bulkState;
    if (!s.startDate || !s.endDate) {
      toast.error("Pick the date range");
      return null;
    }
    if (s.endDate < s.startDate) {
      toast.error("The end date is before the start date");
      return null;
    }
    if (!s.startTime || !s.endTime || s.endTime < s.startTime) {
      toast.error("The end time must be at or after the start time");
      return null;
    }
    if (s.weekdays.length === 0) {
      toast.error("Pick at least one weekday");
      return null;
    }
    const price = (value: string, label: string): number | undefined | null => {
      if (!value.trim()) return undefined;
      const parsed = Number(value);
      if (!Number.isFinite(parsed) || parsed < 0) {
        toast.error(`${label} must be a number, 0 or more`);
        return null;
      }
      return parsed;
    };
    const memberPrice = price(s.memberPrice, "Member price");
    const nonMemberPrice = price(s.nonMemberPrice, "Non-member price");
    if (memberPrice === null || nonMemberPrice === null) return null;
    const label = s.label.trim();
    const payload: BulkTeeTimePricingRequest = {
      start_date: s.startDate,
      end_date: s.endDate,
      start_time: s.startTime.slice(0, 5),
      end_time: s.endTime.slice(0, 5),
      weekdays: s.weekdays.length === WEEKDAY_KEYS.length ? undefined : s.weekdays,
      member_price: memberPrice,
      non_member_price: nonMemberPrice,
      women_only: s.womenOnly === "unchanged" ? undefined : s.womenOnly === "on",
      band_label: label ? label : undefined,
    };
    if (
      payload.member_price === undefined &&
      payload.non_member_price === undefined &&
      payload.women_only === undefined &&
      payload.band_label === undefined
    ) {
      toast.error("Change at least one of: member price, non-member price, women only, label");
      return null;
    }
    return payload;
  };

  const updateBulkState = (patch: Partial<BulkPricingFormState>) => {
    setBulkState((prev) => ({ ...prev, ...patch }));
    setBulkPreview(null);
    setBulkDone(null);
  };

  const submitBulkPricing = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (bulkPreview) {
      bulkPricingMutation.mutate(
        { ...bulkPreview.payload, dry_run: false },
        {
          onSuccess: (result) => {
            toast.success(`Updated ${result.updated} tee time${result.updated === 1 ? "" : "s"}`);
            setBulkPreview(null);
            setBulkDone(result);
          },
          onError: (error: unknown) => {
            toast.error(getErrorMessage(error, "Unable to update tee time prices"));
          },
        },
      );
      return;
    }
    const payload = buildBulkPayload();
    if (!payload) return;
    bulkPricingMutation.mutate(
      { ...payload, dry_run: true },
      {
        onSuccess: (result) => {
          setBulkDone(null);
          setBulkPreview({ payload, result });
        },
        onError: (error: unknown) => {
          toast.error(getErrorMessage(error, "Unable to check matching tee times"));
        },
      },
    );
  };

  const submitGenerateForm = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const payload: GenerateTeeTimesRequest = {
      startDate: generateState.startDate,
      startTime: ensureSeconds(generateState.startTime),
      endDate: generateState.endDate,
      endTime: ensureSeconds(generateState.endTime),
      timeIntervalMinutes: Number.parseInt(generateState.timeIntervalMinutes, 10) || 15,
      memberBasePrice: Number.parseFloat(generateState.memberBasePrice) || 0,
      nonMemberBasePrice: Number.parseFloat(generateState.nonMemberBasePrice) || 0,
      discountPercentage: generateState.discountPercentage
        ? Number.parseFloat(generateState.discountPercentage)
        : undefined,
      notes: generateState.notes || undefined,
    };

    generateMutation.mutate(payload, {
      onSuccess: (response) => {
        toast.success(
          `Generated ${response.count ?? response.data?.length ?? 0} tee times`,
        );
        handleClose();
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to generate tee times"));
      },
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Schedule"
        actions={
          canManage ? (
            <>
              <Button variant="outline" onClick={() => setDialogMode("generate")}>Generate schedule</Button>
              <AppDropdown>
                <AppDropdownTrigger asChild>
                  <Button variant="outline">
                    More <ChevronDown className="size-4" />
                  </Button>
                </AppDropdownTrigger>
                <AppDropdownContent align="end" className="w-52">
                  <AppDropdownItem onSelect={() => setDialogMode("bulkPricing")}>Update prices</AppDropdownItem>
                  <AppDropdownItem onSelect={() => setDialogMode("closure")}>Close the course</AppDropdownItem>
                </AppDropdownContent>
              </AppDropdown>
              <Button onClick={() => {
                setSelectedTeeTime(null);
                setFormState({ ...INITIAL_TEE_TIME_FORM, teeDate: date });
                setFormError("");
                setDialogMode("create");
              }}>
                <Plus className="size-4" /> New tee time
              </Button>
            </>
          ) : null
        }
      />

      <div className="golf-sheet-controls">
        <div className="golf-sheet-day">
          <Button variant="outline" size="icon" aria-label="Previous day" onClick={() => moveDate(-1)}><ChevronLeft /></Button>
          <label>
            <span className="sr-only">Tee sheet date</span>
            <input type="date" value={date} onChange={(event) => selectDate(event.target.value)} />
          </label>
          <Button variant="outline" size="icon" aria-label="Next day" onClick={() => moveDate(1)}><ChevronRight /></Button>
          {date !== today ? <Button size="sm" variant="ghost" onClick={() => selectDate(today)}>Today</Button> : null}
        </div>
      </div>

      {teeTimesQuery.isError ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-card p-4">
          Couldn’t load the tee sheet for this date.
          <Button variant="outline" size="sm" onClick={() => void teeTimesQuery.refetch()}>Retry</Button>
        </div>
      ) : null}
      <AppDataTable<TeeTime>
        className="golf-tee-sheet"
        data={displayedTeeTimes}
        columns={columns}
        isLoading={teeTimesQuery.isLoading}
        selection={{
          getRowId: (t) => t.id,
          exportName: "tee-times",
          actions: canManage
            ? (rows, clear) => (
                <>
                  {([
                    [true, "Open for booking", "opened for booking"],
                    [false, "Close for booking", "closed for booking"],
                  ] as const).map(([isAvailable, label, done]) => (
                    <BulkActionButton
                      key={label}
                      rows={rows.filter((slot) => !slot.isCancelled && !slot.courseClosed && slotStatus(slot) !== "booked")}
                      label={label}
                      done={done}
                      rowLabel={(t) => `${t.teeDate} ${String(t.teeTime ?? "").slice(0, 5)}`}
                      run={(t) => updateTeeTime(t.id, { isAvailable })}
                      onDone={() => {
                        clear();
                        void teeTimesQuery.refetch();
                      }}
                    />
                  ))}
                </>
              )
            : undefined,
        }}
        onRowClick={(teeTime) => openSlot(teeTime, "view")}
        search={{
          value: searchTerm,
          onChange: (value) => { setSearchTerm(value.slice(0, 100)); setPage(1); },
          placeholder: "Search times or notes",
        }}
        filters={
          <>
            <FilterSelect
              label="Status"
              value={statusFilter}
              onChange={(value) => { setStatusFilter(value as ScheduleStatus); setPage(1); }}
              options={[
                { label: "All slots", value: "all" },
                { label: "Open", value: "open" },
                { label: "Booked", value: "booked" },
                { label: "Closed", value: "closed" },
              ]}
            />
            <FilterSelect
              label="Time of day"
              value={timeSlotFilter}
              onChange={(value) => { setTimeSlotFilter(value); setPage(1); }}
              options={[
                { label: "All", value: "all" },
                { label: "Morning", value: "morning" },
                { label: "Afternoon", value: "afternoon" },
                { label: "Evening", value: "evening" },
              ]}
            />
          </>
        }
        pagination={{
          page,
          pageSize,
          total: teeTimesQuery.data?.total ?? displayedTeeTimes.length,
          onPageChange: setPage,
          onPageSizeChange: (size) => {
            setPageSize(size);
            setPage(1);
          },
          showPageSizeControl: true,
        }}
        emptyState={{
          title: statusFilter === "all" ? "No tee times for this date" : `No ${statusFilter} tee times for this date`,
        }}
      />

      <AppDetailDialog
        open={isViewOpen}
        onOpenChange={(open) => {
          if (!open) handleClose();
        }}
        title="Tee time overview"
        sections={detailSections}
        actions={
          <>
            {canOpenStarter && selectedTeeTime?.teeDate ? (
              <Button variant="outline" asChild>
                <Link href={{ pathname: "/starter", query: { date: selectedTeeTime.teeDate } }}>
                  Check-in for this date
                </Link>
              </Button>
            ) : null}
            {canManage && selectedTeeTime ? (
              <AppDialogActionButton variant="secondary" onClick={() => openSlot(detailQuery.data ?? selectedTeeTime, "edit")}>
                Edit
              </AppDialogActionButton>
            ) : null}
          </>
        }
      />

      <AppFormDialog
        as="sheet"
        open={isEditOpen || isCreateOpen}
        onOpenChange={(open) => {
          if (!open && !createMutation.isPending && !updateMutation.isPending) handleClose();
        }}
        title={isEditOpen ? "Edit tee time" : "New tee time"}
        description={isEditOpen && selectedTeeTime ? `${normalizeTimeInput(selectedTeeTime.teeTime)} · ${selectedTeeTime.currentPlayers ?? 0} booked` : "Add a single slot to the tee sheet."}
        tone={isEditOpen && formState.availability === "cancelled" && !selectedTeeTime?.isCancelled ? "danger" : "primary"}
        onSubmit={(event) => submitTeeTimeForm(isEditOpen ? "edit" : "create", event)}
        submitLabel={isEditOpen && formState.availability === "cancelled" && !selectedTeeTime?.isCancelled ? "Cancel tee time" : isEditOpen ? "Save changes" : "Create tee time"}
        isSubmitting={createMutation.isPending || updateMutation.isPending}
      >
        {formError ? <p role="alert" className="rounded-lg border border-destructive/25 px-3 py-2 text-sm text-destructive">{formError}</p> : null}
        <fieldset className="grid gap-3">
          <legend className="mb-2 text-sm font-semibold">Time and capacity</legend>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Date" type="date" required value={formState.teeDate} onChange={(event) => setFormState((prev) => ({ ...prev, teeDate: event.target.value }))} />
            <FormField label="Start time" type="time" required value={formState.teeTime} onChange={(event) => setFormState((prev) => ({ ...prev, teeTime: event.target.value }))} />
            <FormField label="Capacity" type="number" required min={Math.max(1, selectedTeeTime?.currentPlayers ?? 0)} value={formState.maxPlayers} onChange={(event) => setFormState((prev) => ({ ...prev, maxPlayers: event.target.value }))} />
            <SelectField
              label="Booking status"
              value={formState.availability}
              onChange={(value) => setFormState((prev) => ({ ...prev, availability: value as TeeTimeFormState["availability"] }))}
              options={[
                { label: "Open for booking", value: "open" },
                { label: "Closed to new bookings", value: "closed" },
                ...(isEditOpen ? [{ label: "Cancelled", value: "cancelled" }] : []),
              ]}
            />
          </div>
        </fieldset>
        {isEditOpen && formState.availability === "cancelled" && !selectedTeeTime?.isCancelled ? (
          <div className="grid gap-2 rounded-md border border-amber-300 bg-amber-50 p-3">
            <p className="text-sm text-amber-900">Cancelling this slot cancels its bookings and refunds paid bookings to golfers’ wallets.</p>
            <FormField label="Reason shown to golfers" value={formState.cancellationReason} onChange={(event) => setFormState((prev) => ({ ...prev, cancellationReason: event.target.value }))} />
          </div>
        ) : null}
        <fieldset className="grid grid-cols-2 gap-3">
          <legend className="mb-2 text-sm font-semibold">Prices</legend>
          <FormField label="Member price (₦)" type="number" required min={0} step=".01" value={formState.memberBasePrice} onChange={(event) => setFormState((prev) => ({ ...prev, memberBasePrice: event.target.value }))} />
          <FormField label="Guest price (₦)" type="number" required min={0} step=".01" value={formState.nonMemberBasePrice} onChange={(event) => setFormState((prev) => ({ ...prev, nonMemberBasePrice: event.target.value }))} />
        </fieldset>
        <details key={dialogMode} className="rounded-md border border-border bg-card p-3">
          <summary className="cursor-pointer text-sm font-medium">More settings</summary>
          <div className="mt-3 grid gap-3">
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Duration (minutes)" type="number" min={1} value={formState.durationMinutes} onChange={(event) => setFormState((prev) => ({ ...prev, durationMinutes: event.target.value }))} />
              <SelectField label="Time of day" value={formState.timeSlot || "automatic"} onChange={(value) => setFormState((prev) => ({ ...prev, timeSlot: value === "automatic" ? "" : value as TeeTimeFormState["timeSlot"] }))} options={[
                { label: "Automatic", value: "automatic" }, { label: "Morning", value: "morning" },
                { label: "Afternoon", value: "afternoon" }, { label: "Evening", value: "evening" },
              ]} />
              <FormField label="Discount (%)" type="number" min={0} max={100} step=".01" value={formState.discountPercentage} onChange={(event) => setFormState((prev) => ({ ...prev, discountPercentage: event.target.value }))} />
              <FormField label="Final price (₦)" type="number" min={0} step=".01" value={formState.finalPrice} onChange={(event) => setFormState((prev) => ({ ...prev, finalPrice: event.target.value }))} />
            </div>
            <FormField label="Band label" value={formState.bandLabel} onChange={(event) => setFormState((prev) => ({ ...prev, bandLabel: event.target.value.slice(0, 60) }))} />
            <CheckboxField label="Women only (staff bookings exempt)" checked={formState.womenOnly} onChange={(checked) => setFormState((prev) => ({ ...prev, womenOnly: checked }))} />
            <TextareaField label="Notes" value={formState.notes} onChange={(event) => setFormState((prev) => ({ ...prev, notes: event.target.value }))} />
          </div>
        </details>
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={dialogMode === "bulkPricing"}
        onOpenChange={(open) => {
          if (!open && !bulkPricingMutation.isPending) handleClose();
        }}
        title="Bulk update prices"
        onSubmit={submitBulkPricing}
        submitLabel={
          bulkPreview
            ? `Update ${bulkPreview.result.matched} tee time${bulkPreview.result.matched === 1 ? "" : "s"}`
            : "Check matching tee times"
        }
        isSubmitting={bulkPricingMutation.isPending}
        size="xl"
      >
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="From date"
            type="date"
            value={bulkState.startDate}
            onChange={(event) => updateBulkState({ startDate: event.target.value })}
            required
          />
          <FormField
            label="To date (inclusive)"
            type="date"
            value={bulkState.endDate}
            onChange={(event) => updateBulkState({ endDate: event.target.value })}
            required
          />
          <FormField
            label="From time"
            type="time"
            value={bulkState.startTime}
            onChange={(event) => updateBulkState({ startTime: event.target.value })}
            required
          />
          <FormField
            label="To time (inclusive)"
            type="time"
            value={bulkState.endTime}
            onChange={(event) => updateBulkState({ endTime: event.target.value })}
            required
          />
        </div>
        <div className="flex flex-col gap-2">
          <span className="text-xs font-semibold text-muted-foreground">Weekdays</span>
          <div className="flex flex-wrap gap-2">
            {WEEKDAY_KEYS.map((day) => (
              <WeekdayCheckbox
                key={day}
                label={capitalize(day).slice(0, 3)}
                checked={bulkState.weekdays.includes(day)}
                onChange={(checked) =>
                  updateBulkState({
                    weekdays: checked
                      ? WEEKDAY_KEYS.filter((d) => d === day || bulkState.weekdays.includes(d))
                      : bulkState.weekdays.filter((d) => d !== day),
                  })
                }
              />
            ))}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          Leave a field blank to keep each tee time&apos;s current value.
        </p>
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="Member price"
            type="number"
            value={bulkState.memberPrice}
            placeholder="Unchanged"
            onChange={(event) => updateBulkState({ memberPrice: event.target.value })}
          />
          <FormField
            label="Non-member price"
            type="number"
            value={bulkState.nonMemberPrice}
            placeholder="Unchanged"
            onChange={(event) => updateBulkState({ nonMemberPrice: event.target.value })}
          />
          <SelectField
            label="Women only"
            value={bulkState.womenOnly}
            onChange={(value) =>
              updateBulkState({ womenOnly: value as BulkPricingFormState["womenOnly"] })
            }
            options={[
              { label: "Unchanged", value: "unchanged" },
              { label: "On (women only)", value: "on" },
              { label: "Off (everyone)", value: "off" },
            ]}
          />
          <FormField
            label="Label (e.g. Ladies' morning)"
            value={bulkState.label}
            placeholder="Unchanged"
            onChange={(event) => updateBulkState({ label: event.target.value.slice(0, 60) })}
          />
        </div>
        {bulkPreview ? (
          <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            {bulkPreview.result.matched} tee time{bulkPreview.result.matched === 1 ? "" : "s"} match
            {bulkPreview.result.withBookings > 0
              ? ` (${bulkPreview.result.withBookings} have bookings — those bookings keep the price already paid).`
              : "."}
            {bulkPreview.result.matched > 0
              ? " Click Update to apply."
              : " Nothing to update — adjust the range."}
          </div>
        ) : null}
        {bulkDone ? (
          <div className="rounded-md border border-primary/30 bg-muted p-3 text-sm text-foreground">
            Updated {bulkDone.updated} tee time{bulkDone.updated === 1 ? "" : "s"}.
          </div>
        ) : null}
      </AppFormDialog>

      <AppFormDialog
        open={dialogMode === "closure"}
        onOpenChange={(open) => {
          if (!open) handleClose();
        }}
        title="Apply closure to existing bookings"
        onSubmit={submitClosureForm}
        submitLabel="Cancel bookings & refund"
        isSubmitting={applyClosureMutation.isPending}
      >
        <label className="flex flex-col gap-2">
          <span className="text-xs font-semibold text-muted-foreground">Closure type</span>
          <Select
            value={closureState.mode}
            onValueChange={(value) =>
              setClosureState((prev) => ({ ...prev, mode: value as ClosureFormState["mode"] }))
            }
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="weekday">Weekday closed in settings (all future dates)</SelectItem>
              <SelectItem value="range">Date range (also cancels those tee times)</SelectItem>
            </SelectContent>
          </Select>
        </label>
        {closureState.mode === "weekday" ? (
          <label className="flex flex-col gap-2">
            <span className="text-xs font-semibold text-muted-foreground">Weekday</span>
            <Select
              value={closureState.weekday}
              onValueChange={(value) =>
                setClosureState((prev) => ({ ...prev, weekday: value as ClosureFormState["weekday"] }))
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"] as const).map((day) => (
                  <SelectItem key={day} value={day}>
                    {capitalize(day)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <FormField
              label="From"
              type="date"
              value={closureState.startDate}
              onChange={(event) =>
                setClosureState((prev) => ({ ...prev, startDate: event.target.value }))
              }
              required
            />
            <FormField
              label="To (inclusive)"
              type="date"
              value={closureState.endDate}
              onChange={(event) =>
                setClosureState((prev) => ({ ...prev, endDate: event.target.value }))
              }
            />
          </div>
        )}
        <FormField
          label="Reason shown to golfers (defaults to the closed-day message)"
          value={closureState.reason}
          placeholder="e.g. Course maintenance"
          onChange={(event) =>
            setClosureState((prev) => ({ ...prev, reason: event.target.value }))
          }
        />
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={closureConfirm != null}
        onOpenChange={(open) => {
          if (!open && !applyClosureMutation.isPending) {
            setClosureConfirm(null);
            setClosureConfirmText("");
          }
        }}
        title="Confirm closure"
        description={
          closureConfirm
            ? `${closureConfirm.start_date} – ${closureConfirm.end_date ?? closureConfirm.start_date}`
            : undefined
        }
        onSubmit={submitClosureConfirm}
        submitLabel="Cancel bookings & refund"
        isSubmitting={applyClosureMutation.isPending}
      >
        <FormField
          label="Type CLOSE to confirm"
          value={closureConfirmText}
          placeholder="CLOSE"
          onChange={(event) => setClosureConfirmText(event.target.value)}
          required
        />
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={isGenerateOpen}
        onOpenChange={(open) => {
          if (!open) handleClose();
        }}
        title="Generate tee time schedule"
        onSubmit={submitGenerateForm}
        submitLabel="Generate"
        isSubmitting={generateMutation.isPending}
        size="xl"
      >
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="Start date"
            type="date"
            value={generateState.startDate}
            onChange={(event) =>
              setGenerateState((prev) => ({ ...prev, startDate: event.target.value }))
            }
            required
          />
          <FormField
            label="Start time"
            type="time"
            value={generateState.startTime}
            onChange={(event) =>
              setGenerateState((prev) => ({ ...prev, startTime: event.target.value }))
            }
            required
          />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="End date"
            type="date"
            value={generateState.endDate}
            onChange={(event) =>
              setGenerateState((prev) => ({ ...prev, endDate: event.target.value }))
            }
            required
          />
          <FormField
            label="End time"
            type="time"
            value={generateState.endTime}
            onChange={(event) =>
              setGenerateState((prev) => ({ ...prev, endTime: event.target.value }))
            }
            required
          />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <FormField
            label="Interval (mins)"
            type="number"
            value={generateState.timeIntervalMinutes}
            onChange={(event) =>
              setGenerateState((prev) => ({
                ...prev,
                timeIntervalMinutes: event.target.value,
              }))
            }
            required
          />
          <FormField
            label="Member price"
            type="number"
            value={generateState.memberBasePrice}
            onChange={(event) =>
              setGenerateState((prev) => ({
                ...prev,
                memberBasePrice: event.target.value,
              }))
            }
            required
          />
          <FormField
            label="Guest price"
            type="number"
            value={generateState.nonMemberBasePrice}
            onChange={(event) =>
              setGenerateState((prev) => ({
                ...prev,
                nonMemberBasePrice: event.target.value,
              }))
            }
            required
          />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            label="Discount (%)"
            type="number"
            value={generateState.discountPercentage}
            onChange={(event) =>
              setGenerateState((prev) => ({
                ...prev,
                discountPercentage: event.target.value,
              }))
            }
          />
        </div>
        <TextareaField
          label="Notes"
          value={generateState.notes}
          onChange={(event) =>
            setGenerateState((prev) => ({ ...prev, notes: event.target.value }))
          }
        />
      </AppFormDialog>
    </div>
  );
}

type FormFieldProps = {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  type?: React.HTMLInputTypeAttribute;
  placeholder?: string;
  required?: boolean;
  min?: number;
  max?: number;
  step?: string;
};

function FormField({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
  required,
  min,
  max,
  step,
}: FormFieldProps) {
  return (
    <label className="flex flex-col gap-2">
      <span className="text-xs font-semibold text-muted-foreground">
        {label}
      </span>
      <input
        value={value}
        onChange={onChange}
        type={type}
        placeholder={placeholder}
        required={required}
        min={min}
        max={max}
        step={step}
        className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
    </label>
  );
}

type TextareaFieldProps = {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
};

function TextareaField({ label, value, onChange }: TextareaFieldProps) {
  return (
    <label className="flex flex-col gap-2">
      <span className="text-xs font-semibold text-muted-foreground">
        {label}
      </span>
      <textarea
        value={value}
        onChange={onChange}
        rows={3}
        className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
    </label>
  );
}

type CheckboxFieldProps = {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
};

function CheckboxField({ label, checked, onChange }: CheckboxFieldProps) {
  const fieldId = useId();

  return (
    <label
      htmlFor={fieldId}
      className="group flex items-center gap-3 rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition hover:bg-muted"
    >
      <Checkbox
        id={fieldId}
        checked={checked}
        onCheckedChange={(value) => onChange(Boolean(value))}
        className="size-5"
      />
      <span className="text-sm font-medium text-foreground">{label}</span>
    </label>
  );
}

/** "Ladies' morning" / band label and women-only markers for a tee time. */
export function TeeTimeBandBadges({
  teeTime,
  compact,
}: {
  teeTime: Pick<TeeTime, "bandLabel" | "womenOnly">;
  compact?: boolean;
}) {
  if (!teeTime.bandLabel && !teeTime.womenOnly) return null;
  const size = compact ? "min-w-0 px-1.5 py-0 text-[9px]" : "min-w-0 px-2 py-0.5 text-[10px]";
  return (
    <span className="flex flex-wrap items-center gap-1">
      {teeTime.bandLabel ? (
        <StatusBadge tone="neutral" className={size}>
          {teeTime.bandLabel}
        </StatusBadge>
      ) : null}
      {teeTime.womenOnly ? (
        <StatusBadge tone="accent" className={size}>
          Women only
        </StatusBadge>
      ) : null}
    </span>
  );
}

function WeekdayCheckbox({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const fieldId = useId();
  return (
    <label
      htmlFor={fieldId}
      className="flex items-center gap-2 rounded-md border border-primary/15 bg-card px-2.5 py-1.5 text-sm text-foreground transition hover:bg-muted"
    >
      <Checkbox
        id={fieldId}
        checked={checked}
        onCheckedChange={(value) => onChange(Boolean(value))}
      />
      {label}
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
    <label className="flex flex-col gap-2">
      <span className="text-xs font-semibold text-muted-foreground">
        {label}
      </span>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger aria-label={label} className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring">
          <SelectValue placeholder="Select" />
        </SelectTrigger>
        <SelectContent className="rounded-lg border border-primary/15 bg-card text-sm text-foreground">
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </label>
  );
}



function formatCurrency(value?: number | null) {
  // Was previously mis-encoded mojibake in its fallback strings ("ΓÇö" for
  // "—", "Γéª" for "₦") -- visible to anyone who hit the null/invalid path.
  return formatCurrencySafe(value, "NGN", { locale: "en-NG" });
}

function composeDateTime(date: string, time: string) {
  if (!date || !time) return null;
  const normalized = ensureSeconds(time);
  const composed = new Date(`${date}T${normalized}`);
  if (Number.isNaN(composed.getTime())) return null;
  return composed;
}

function ensureSeconds(time: string) {
  if (!time) return "";
  return time.length === 5 ? `${time}:00` : time;
}

function normalizeTimeInput(time?: string | null) {
  if (!time) return "";
  const parts = time.split(":");
  return parts.length >= 2 ? `${parts[0]}:${parts[1]}` : time;
}

function capitalize(value: string) {
  if (!value) return "—";
  return value.charAt(0).toUpperCase() + value.slice(1);
}



function automaticTimeSlot(value: string): TeeTimeRequest["timeSlot"] {
  const hour = Number(value.slice(0, 2));
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 16) return "afternoon";
  return "evening";
}

function teeTimeForm(slot: TeeTime): TeeTimeFormState {
  const inferredTimeSlot = automaticTimeSlot(slot.teeTime);
  return {
    teeDate: slot.teeDate,
    teeTime: normalizeTimeInput(slot.teeTime),
    durationMinutes: String(slot.durationMinutes),
    timeSlot: slot.timeSlot && slot.timeSlot !== inferredTimeSlot ? slot.timeSlot : "",
    maxPlayers: String(slot.maxPlayers),
    memberBasePrice: String(slot.memberBasePrice),
    nonMemberBasePrice: String(slot.nonMemberBasePrice),
    discountPercentage: slot.discountPercentage?.toString() ?? "",
    finalPrice: slot.finalPrice?.toString() ?? "",
    availability: slot.isCancelled ? "cancelled"
      : slot.isAvailable || (slot.currentPlayers ?? 0) >= slot.maxPlayers ? "open" : "closed",
    cancellationReason: "",
    notes: slot.notes ?? "",
    womenOnly: slot.womenOnly,
    bandLabel: slot.bandLabel ?? "",
  };
}

function teeTimePayload(form: TeeTimeFormState): TeeTimeRequest {
  return {
    teeDate: form.teeDate,
    teeTime: ensureSeconds(form.teeTime),
    durationMinutes: Number(form.durationMinutes || 15),
    timeSlot: form.timeSlot || automaticTimeSlot(form.teeTime),
    maxPlayers: Number(form.maxPlayers),
    memberBasePrice: Number(form.memberBasePrice),
    nonMemberBasePrice: Number(form.nonMemberBasePrice),
    discountPercentage: Number(form.discountPercentage || 0),
    finalPrice: form.finalPrice === "" ? null : Number(form.finalPrice),
    isAvailable: form.availability === "open",
    isCancelled: form.availability === "cancelled",
    cancellationReason: form.availability === "cancelled" ? form.cancellationReason.trim() || undefined : undefined,
    notes: form.notes.trim(),
    womenOnly: form.womenOnly,
    bandLabel: form.bandLabel.trim() || null,
  };
}
