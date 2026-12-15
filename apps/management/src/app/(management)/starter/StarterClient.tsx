"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useEffect, useMemo, useState } from "react";
import { useUrlState } from "@/hooks/use-url-state";
import { format, isMatch } from "date-fns";
import { toast } from "sonner";
import { Check, CreditCard, Loader2, Plus, Printer } from "lucide-react";

import {
  FilterMenu,
  PageTitle,
  RowMenu,
  SearchBox,
  StatusDot,
  TabNav,
} from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { EmptyState, LoadingState, Metric, Panel } from "@/components/ops/panel";
import { OpsCheckbox, OpsFormDialog, OpsInput, OpsSelectContent, OpsSelectTrigger, OpsSheet } from "@/components/ops/controls";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Select, SelectItem, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { StarterBooking, TeeTime } from "@/api/schemas/tee-times.schema";
import type { StarterParticipant } from "@/api/schemas/rounds.schema";
import type { Account } from "@/api/schemas/accounts.schema";
import {
  useCancelBookingById,
  useStarterBookTeeTime,
  useTeeTimeQuote,
  useStarterBookings,
  useStarterCheckIn,
  useTeeTimes,
} from "@/hooks/api/use-tee-times";
import { useManagementRounds, useStarterParticipants, useValidateStarterParticipant } from "@/hooks/api/use-rounds";
import { useAccounts } from "@/hooks/api/use-accounts";
import { usePaceOfPlay } from "@/hooks/use-pace-of-play";
import { useMe } from "@/hooks/use-me";
import { useCanManage } from "@/hooks/use-access";
import { normalizeRole } from "@/lib/roles";
import { getErrorMessage } from "@/lib/errors";
import { getBookingCancellationQuote, type BookingCancellationQuote } from "@/api/agents/tee-times";
import { cn } from "@/lib/utils";
import { TeeTimeBandBadges } from "../tee-times/TeeTimesClient";
import { BookingCheckoutSheet } from "./BookingCheckoutSheet";
import { MemberSeats } from "./MemberSeats";
import { getCheckInStatus } from "@/lib/check-in-status";

type Tab = "today" | "rounds" | "course";
const TABS: Array<{ label: string; value: Tab }> = [
  { label: "Bookings", value: "today" },
  { label: "Group check-in", value: "rounds" },
  { label: "Pace of play", value: "course" },
];
const TAB_KEYS: readonly Tab[] = ["today", "rounds", "course"];

const BOOKING_FILTERS = [
  { value: "all", label: "All bookings" },
  { value: "ready", label: "Ready" },
  { value: "blocked", label: "Blocked" },
  { value: "checked_in", label: "Checked in" },
  { value: "cancelled", label: "Cancelled" },
] as const;

const STALLED_MINUTES = 20;
const CLUB_DATE = new Intl.DateTimeFormat("sv-SE", { timeZone: "Africa/Lagos" });
const CLUB_TIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Africa/Lagos", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

/** The API's check-in *window* refusals — the only check-in errors staff may override. */
const CHECK_IN_WINDOW_ERROR = /^Check-in (is only allowed on the tee date|opens at|closed at) /;
const isCheckInWindowError = (error: unknown, message: string) => {
  const data = (error as { response?: { data?: { code?: unknown; detail?: { code?: unknown } } } })?.response?.data;
  if (data?.code === "CHECK_IN_WINDOW" || data?.detail?.code === "CHECK_IN_WINDOW") return true;
  return CHECK_IN_WINDOW_ERROR.test(message.trim());
};

/** Mirrors the API's PAYMENT_SUCCESS_STATUSES (services/payment.py). */
const isPaid = (status: string | null | undefined) =>
  ["completed", "success", "successful", "paid"].includes(String(status ?? "").trim().toLowerCase());

const naira = (value?: number | null) =>
  value == null ? "—" : `₦${Number(value).toLocaleString("en-NG", { maximumFractionDigits: 0 })}`;

function sinceLabel(timestamp: number | null): string {
  if (timestamp === null) return "No scores yet";
  const min = Math.floor((Date.now() - timestamp) / 60000);
  if (min < 1) return "Just now";
  if (min < 60) return `${min} min ago`;
  return `${Math.floor(min / 60)}h ${min % 60}m ago`;
}

const bookerName = (b: StarterBooking) =>
  [b.accountFirstName, b.accountLastName].filter(Boolean).join(" ") || b.accountUsername || b.accountEmail || "Golfer";
const golferName = (a: Account) => [a.firstName, a.lastName].filter(Boolean).join(" ") || a.username || a.email || "Golfer";

const INITIAL_BOOKING = { players: "1", specialRequests: "", autoCheckIn: true };

/**
 * The starter desk. Today: the tee sheet for the day beside everyone booked
 * on it (book walk-ins, check in, cancel). Rounds: the day's rounds and their
 * players (validate starting hole). On course: live pace of play.
 */
export const StarterClient = () => {
  const canManageStarter = useCanManage("starter");
  const [hasMounted, setHasMounted] = useState(false);
  useEffect(() => setHasMounted(true), []);
  const { account: me } = useMe();
  const myRole = normalizeRole(me?.accountType);
  // Starter accounts run this desk from their portal (the API lets them through).
  const canManage = hasMounted && (canManageStarter || myRole === "starter");
  // Staff/admin may cancel and override the check-in window; the API enforces the same.
  const canStaffOverride = myRole === "admin" || myRole === "staff";

  const now = new Date();
  const today = CLUB_DATE.format(now);

  const [tab, setTab] = useUrlState<Tab>("tab", "today", TAB_KEYS);
  const [requestedDate, setDate] = useUrlState("date", today);
  const date = isMatch(requestedDate, "yyyy-MM-dd") ? requestedDate : today;
  // Check-in and seat charges happen at the desk on the day only.
  const isToday = date === today;
  const [bookingSearch, setBookingSearch] = useUrlState("q", "");
  const [bookingStatus, setBookingStatus] = useUrlState("status", "all");

  const [pickingWalkInSlot, setPickingWalkInSlot] = useState(false);
  const [bookingTeeTime, setBookingTeeTime] = useState<TeeTime | null>(null);
  const teeTimesQuery = useTeeTimes({
    page: 1,
    pageSize: 100,
    isAvailable: true,
    startDate: date,
    endDate: date,
  }, { enabled: pickingWalkInSlot || bookingTeeTime !== null });
  const clubTime = CLUB_TIME.format(now);
  const walkInSlots = (teeTimesQuery.data?.items ?? [])
    .filter((slot) =>
      slot.teeDate === date && slot.isAvailable !== false && !slot.isCancelled &&
      (slot.currentPlayers ?? 0) < slot.maxPlayers &&
      (date > today || slot.teeTime.slice(0, 5) >= clubTime),
    )
    .sort((a, b) => a.teeTime.localeCompare(b.teeTime));

  const dayBookingsQuery = useStarterBookings({ teeDate: date }, { refreshWindow: tab === "today" && isToday });
  const dayBookings = useMemo(() => dayBookingsQuery.data ?? [], [dayBookingsQuery.data]);
  const [checkoutId, setCheckoutId] = useState<string | null>(null);
  const checkoutBooking = dayBookings.find((booking) => booking.id === checkoutId);
  const shownBookings = useMemo(() => {
    const search = bookingSearch.trim().toLowerCase();
    return dayBookings
      .filter((booking) => {
        const { kind } = getCheckInStatus(booking);
        if (bookingStatus === "waiting" && kind !== "ready" && kind !== "blocked") return false;
        if (bookingStatus !== "all" && bookingStatus !== "waiting" && bookingStatus !== kind) return false;
        const name = [booking.accountFirstName, booking.accountLastName].filter(Boolean).join(" ");
        return !search || [name, booking.accountUsername, booking.accountEmail, booking.accountTybid,
          booking.accountPhoneNumber, booking.bookingReference]
          .some((value) => value?.toLowerCase().includes(search));
      })
      .sort((a, b) => (a.teeTime ?? "99:99").localeCompare(b.teeTime ?? "99:99"));
  }, [dayBookings, bookingSearch, bookingStatus]);
  const bookingCounts = useMemo(() => {
    const counts = { all: dayBookings.length, ready: 0, blocked: 0, checked_in: 0, cancelled: 0 };
    for (const booking of dayBookings) counts[getCheckInStatus(booking).kind] += 1;
    return counts;
  }, [dayBookings]);

  const bookingSelection = useListSelection(
    shownBookings,
    (booking) => booking.id,
    (booking) => canManage && getCheckInStatus(booking).kind === "ready",
  );

  const [golfer, setGolfer] = useState<Account | null>(null);
  const [golferSearch, setGolferSearch] = useState("");
  const [debouncedGolferSearch, setDebouncedGolferSearch] = useState("");
  const [bookingForm, setBookingForm] = useState(INITIAL_BOOKING);
  useEffect(() => {
    const t = setTimeout(() => setDebouncedGolferSearch(golferSearch.trim()), 300);
    return () => clearTimeout(t);
  }, [golferSearch]);
  const golferResults = useAccounts(
    { search: debouncedGolferSearch, pageSize: 8, page: 1 },
    { enabled: Boolean(bookingTeeTime) && debouncedGolferSearch.length >= 2 },
  );
  const bookMutation = useStarterBookTeeTime(bookingTeeTime?.id ?? "");
  const quoteQuery = useTeeTimeQuote(bookingTeeTime?.id, golfer?.id, Number(bookingForm.players) || 1);
  const quote = quoteQuery.data;
  const priceLines = quote
    ? (["member", "non_member", "override"] as const)
        .map((tier) => {
          const seats = quote.seats.filter((s) => s.price_tier === tier);
          if (!seats.length) return null;
          const label = tier === "member" ? "member" : tier === "non_member" ? "non-member" : "special rate";
          return `${seats.length} × ${naira(seats[0].price)} ${label}`;
        })
        .filter(Boolean)
        .join(" + ")
    : "";

  const openBooking = (teeTime: TeeTime) => {
    setPickingWalkInSlot(false);
    setBookingTeeTime(teeTime);
    setGolfer(null);
    setGolferSearch("");
    setBookingForm(INITIAL_BOOKING);
  };

  const submitBooking = () => {
    if (!bookingTeeTime || bookMutation.isPending) return;
    if (!golfer) {
      toast.error("Pick the golfer");
      return;
    }
    const players = Number(bookingForm.players);
    if (!Number.isFinite(players) || players < 1) {
      toast.error("At least 1 player");
      return;
    }
    if (!quote || quoteQuery.isFetching || quoteQuery.isError) {
      toast.error("Wait for a valid price before charging the wallet.");
      return;
    }
    // Walk-ins pay from the golfer's TYB wallet; the server prices the seats.
    bookMutation.mutate(
      {
        accountId: golfer.id,
        playersCount: players,
        specialRequests: bookingForm.specialRequests.trim() || undefined,
        autoCheckIn: isToday && bookingForm.autoCheckIn,
      },
      {
        onSuccess: (result) => {
          toast.success(`${golferName(golfer)} booked at ${bookingTeeTime.teeTime.slice(0, 5)}`, {
            description: result.data?.autoCheckInSkipped ?? result.data?.auto_check_in_skipped ?? undefined,
          });
          setBookingTeeTime(null);
          void dayBookingsQuery.refetch();
          void teeTimesQuery.refetch();
        },
        onError: (error) => toast.error(getErrorMessage(error, "Couldn't book")),
      },
    );
  };

  // ---- Check in / override / cancel ---------------------------------------------------
  const checkInMutation = useStarterCheckIn();
  const cancelMutation = useCancelBookingById();
  const [forceTarget, setForceTarget] = useState<{ booking: StarterBooking; why: string } | null>(null);
  const [forceReason, setForceReason] = useState("");
  const [cancelTarget, setCancelTarget] = useState<StarterBooking | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelRefund, setCancelRefund] = useState(true);
  const [cancelOverride, setCancelOverride] = useState(false);
  const [cancelQuote, setCancelQuote] = useState<BookingCancellationQuote | null>(null);

  const refreshDay = () => void dayBookingsQuery.refetch();

  const checkIn = (booking: StarterBooking) =>
    checkInMutation.mutate(
      { bookingId: booking.id, payload: { notes: "Checked in at starter desk" } },
      {
        onSuccess: () => {
          toast.success(`${bookerName(booking)} checked in`);
          refreshDay();
        },
        onError: (error) => {
          const message = getErrorMessage(error, "Check-in failed");
          refreshDay();
          // Outside the check-in window: staff can override with a recorded reason.
          if (canStaffOverride && isCheckInWindowError(error, message)) {
            setForceReason("");
            setForceTarget({ booking, why: message });
            return;
          }
          toast.error(message);
        },
      },
    );

  const submitForce = () => {
    if (!forceTarget) return;
    if (!forceReason.trim()) {
      toast.error("Give a reason");
      return;
    }
    checkInMutation.mutate(
      { bookingId: forceTarget.booking.id, payload: { notes: "Checked in at starter desk", force: true, reason: forceReason.trim() } },
      {
        onSuccess: () => {
          toast.success(`${bookerName(forceTarget.booking)} checked in`);
          setForceTarget(null);
          refreshDay();
        },
        onError: (error) => toast.error(getErrorMessage(error, "Check-in failed")),
      },
    );
  };

  const openCancel = (booking: StarterBooking) => {
    setCancelReason("");
    setCancelRefund(isPaid(booking.paymentStatus));
    setCancelOverride(Boolean(booking.isStarterCheckedIn));
    setCancelQuote(null);
    setCancelTarget(booking);
    getBookingCancellationQuote(booking.id)
      .then((quote) => {
        setCancelQuote(quote);
        if (!quote.is_paid) setCancelRefund(false);
      })
      .catch(() => {});
  };

  const submitCancel = () => {
    if (!cancelTarget) return;
    if (!cancelReason.trim()) {
      toast.error("Give a reason");
      return;
    }
    cancelMutation.mutate(
      { bookingId: cancelTarget.id, payload: { reason: cancelReason.trim(), refund_to_wallet: cancelRefund, override: cancelOverride } },
      {
        onSuccess: (response) => {
          const result = response?.data;
          toast.success(result?.refunded ? `Cancelled · ${naira(result.refund_amount ?? 0)} refunded` : "Cancelled");
          setCancelTarget(null);
          refreshDay();
        },
        onError: (error) => toast.error(getErrorMessage(error, "Couldn't cancel")),
      },
    );
  };

  // ---- Rounds: the day's rounds and their players --------------------------------------
  const roundsQuery = useManagementRounds({ page: 1, pageSize: 100, startDate: date });
  const rounds = useMemo(() => roundsQuery.data?.items ?? [], [roundsQuery.data]);
  const [roundParam, setRoundParam] = useUrlState("round", "");
  const roundId = roundParam || null;
  const setRoundId = (id: string | null) => setRoundParam(id ?? "");
  const selectedRound = rounds.find((r) => r.id === roundId) ?? null;
  const [startingHole, setStartingHole] = useState("1");
  const participantsQuery = useStarterParticipants(selectedRound?.id ?? undefined);
  const participants = useMemo(() => participantsQuery.data ?? [], [participantsQuery.data]);
  const validateMutation = useValidateStarterParticipant();
  const playerSelection = useListSelection(participants, (p) => p.accountId ?? "", (p) => canManage && Boolean(p.accountId) && !p.isValidated);

  const validate = (player: StarterParticipant) =>
    validateMutation.mutateAsync({
      roundId: selectedRound!.id,
      accountId: player.accountId!,
      payload: { startingHole: Number(startingHole) || 1, notes: "Starter validation" },
    });

  // ---- On course: live pace of play for the day's open rounds ------------------------------
  const openRoundIds = useMemo(() => rounds.filter((r) => !r.isComplete).map((r) => r.id), [rounds]);
  const pace = usePaceOfPlay(openRoundIds);
  const paceRows = openRoundIds
    .map((id) => {
      const entry = pace.roundsById.get(id);
      if (!entry) return null;
      const { round, lastScoreAt, lastLiveEventAt } = entry;
      const holeCount = round.holeCount ?? 18;
      const players = round.participants ?? [];
      const done = players.reduce((max, p) => Math.max(max, p.holesCompleted ?? 0), 0);
      const finished = players.length > 0 && players.every((p) => (p.holesCompleted ?? 0) >= holeCount);
      const hole = finished ? null : (((round.startingHole ?? 1) - 1 + done) % holeCount) + 1;
      const last = lastScoreAt ?? lastLiveEventAt;
      // eslint-disable-next-line react-hooks/purity
      const stalled = !finished && last !== null && (Date.now() - last) / 60000 > STALLED_MINUTES;
      const names = players
        .map((p) => (p.firstName ? `${p.firstName} ${p.lastName ?? ""}`.trim() : p.username ?? "Player"))
        .join(", ");
      return { id, round, holeCount, done, finished, hole, last, stalled, names };
    })
    .filter((row): row is NonNullable<typeof row> => row !== null);
  const live = pace.connectionStatus === "open";

  const dateLabel = format(new Date(`${date}T00:00:00`), "EEE d MMM");

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Check-in"
        actions={
          <>
            <OpsInput
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value || today)}
              aria-label="Date"
              className="h-9 w-34 sm:w-40"
            />
            {!isToday ? <Button variant="ghost" onClick={() => setDate(today)}>Today</Button> : null}
            <Button variant="outline" className="print:hidden" onClick={() => window.print()}>
              <Printer className="size-4" /> Print
            </Button>
            {tab === "today" && canManage && date >= today ? (
              <Button className="print:hidden" onClick={() => setPickingWalkInSlot(true)}>
                <Plus className="size-4" /> Walk-in checkout
              </Button>
            ) : null}
          </>
        }
      />

      <div className="print:hidden">
        <TabNav
          label="Check-in views"
          value={tab}
          onChange={(v) => setTab(v as Tab)}
          tabs={TABS.map((t) => ({
            ...t,
            count: t.value === "rounds" ? rounds.length : t.value === "course" ? paceRows.filter((r) => !r.finished).length : undefined,
          }))}
        />
      </div>

      {tab === "today" ? (
        <section className="golf-arrivals" aria-labelledby="golf-bookings-title">
          <header className="golf-arrivals-header">
            <div>
              <h2 id="golf-bookings-title">Bookings</h2>
              <time dateTime={date}>{dateLabel}</time>
            </div>
            <div className="flex flex-wrap items-center gap-2 print:hidden">
              <SearchBox value={bookingSearch} onChange={setBookingSearch} placeholder="Name, ID, phone or reference" />
              <FilterMenu
                label="Status"
                value={bookingStatus}
                onChange={(value) => setBookingStatus(value as typeof bookingStatus)}
                options={BOOKING_FILTERS.map(({ value, label }) => ({
                  value,
                  label: dayBookingsQuery.isSuccess ? `${label} (${bookingCounts[value]})` : label,
                }))}
              />
            </div>
          </header>
          {canManage && isToday ? (
            <SelectionBar
              count={bookingSelection.selected.length}
              total={shownBookings.filter(bookingSelection.canSelect).length}
              allSelected={bookingSelection.allSelected}
              onToggleAll={bookingSelection.toggleAll}
              onClear={bookingSelection.clear}
            >
              <BulkActionButton
                rows={bookingSelection.selected}
                label="Check in"
                done="checked in"
                variant="default"
                rowLabel={(b) => `${bookerName(b)} · ${b.teeTime?.slice(0, 5) ?? ""}`}
                run={(b) => checkInMutation.mutateAsync({ bookingId: b.id, payload: { notes: "Checked in at starter desk" } })}
                onDone={() => {
                  bookingSelection.clear();
                  refreshDay();
                }}
              />
            </SelectionBar>
          ) : null}
          {dayBookingsQuery.isLoading ? (
            <LoadingState label="Loading…" />
          ) : dayBookingsQuery.isError ? (
            <div role="alert" className="flex flex-wrap items-center gap-3 px-4 py-5 text-sm">
              Couldn’t load bookings.
              <Button size="sm" variant="outline" onClick={refreshDay}>Retry</Button>
            </div>
          ) : shownBookings.length === 0 ? (
            <EmptyState label={dayBookings.length ? "No bookings match." : "No bookings for this date."} />
          ) : (
            <>
              <div className="golf-arrivals-columns" aria-hidden="true">
                <span>Time</span><span>Golfer</span><span>Status</span><span className="text-right">Actions</span>
              </div>
              <ul aria-label="Tee time bookings" className="divide-y divide-border">
              {shownBookings.map((b) => {
                const status = getCheckInStatus(b);
                const cancelled = status.kind === "cancelled";
                const playerCount = b.playersCount ?? 1;
                const windowError = "windowError" in status ? status.windowError : undefined;
                return (
                  <li key={b.id} className="golf-arrival">
                    <div className="flex items-center gap-2 pt-0.5">
                      {isToday && bookingSelection.canSelect(b) ? (
                        <Checkbox
                          aria-label={`Select ${bookerName(b)}`}
                          checked={bookingSelection.isSelected(b)}
                          onCheckedChange={(on) => bookingSelection.toggle(b, on === true)}
                        />
                      ) : <span className="w-4 shrink-0" />}
                      <span className="golf-arrival-time">{b.teeTime?.slice(0, 5) || "—"}</span>
                    </div>
                    <div className="min-w-0">
                      <p className="break-words text-sm"><AccountLink accountId={b.accountId}>{bookerName(b)}</AccountLink></p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {[playerCount === 1 ? "1 player" : `${playerCount} players`, b.accountTybid, b.bookingReference].filter(Boolean).join(" · ")}
                      </p>
                      {b.specialRequests ? <p className="mt-1 text-xs text-muted-foreground">{b.specialRequests}</p> : null}
                      {cancelled && Number(b.refundAmount ?? 0) > 0 ? (
                        <p className="mt-1 text-xs text-muted-foreground">Refunded {naira(Number(b.refundAmount))}</p>
                      ) : null}
                      {!cancelled && b.memberPricedSeats.length > 0 ? (
                        <details className="mt-1.5 text-xs">
                          <summary className="w-fit cursor-pointer text-muted-foreground">Member-rate seats</summary>
                          <MemberSeats booking={b} readOnly={!canManage || !isToday} />
                        </details>
                      ) : null}
                    </div>
                    <div className="golf-arrival-status min-w-0">
                      <StatusDot tone={status.tone}>{status.label}</StatusDot>
                      {"reason" in status ? <p className="mt-0.5 text-xs text-muted-foreground">{status.reason}</p> : null}
                    </div>
                    <div className="golf-arrival-action flex items-center gap-2">
                      {status.kind === "ready" && canManage && isToday ? (
                        <Button size="sm" variant="outline" disabled={checkInMutation.isPending} onClick={() => checkIn(b)}>
                          <Check className="size-3.5" /> Check in
                        </Button>
                      ) : null}
                      {canManage && !cancelled && !isPaid(b.paymentStatus) ? (
                        <Button size="sm" variant="outline" onClick={() => setCheckoutId(b.id)}>
                          <CreditCard className="size-3.5" /> Checkout
                        </Button>
                      ) : null}
                      <RowMenu actions={[
                        { label: "Payment details", hidden: canManage && !cancelled && !isPaid(b.paymentStatus), onSelect: () => setCheckoutId(b.id) },
                        {
                          label: "Override check-in window",
                          hidden: !canStaffOverride || !canManage || !isToday || !windowError || !CHECK_IN_WINDOW_ERROR.test(windowError),
                          onSelect: () => {
                            if (!windowError) return;
                            setForceReason("");
                            setForceTarget({ booking: b, why: windowError });
                          },
                        },
                        { label: "Cancel booking", destructive: true, hidden: !canStaffOverride || !canManage || cancelled, onSelect: () => openCancel(b) },
                      ]} />
                    </div>
                  </li>
                );
              })}
              </ul>
            </>
          )}
        </section>
      ) : null}

      {tab === "rounds" ? (
        <div className="grid gap-4 xl:grid-cols-5">
          <Panel title="Rounds" className="xl:col-span-2">
            {roundsQuery.isLoading ? (
              <LoadingState label="Loading…" />
            ) : rounds.length === 0 ? (
              <EmptyState label="No rounds on this day." />
            ) : (
              <ul className="divide-y divide-border">
                {rounds.map((r) => (
                  <li key={r.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setRoundId(r.id);
                        playerSelection.clear();
                      }}
                      className={cn(
                        "flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-muted",
                        r.id === roundId && "bg-muted",
                      )}
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm text-foreground">{r.name ?? r.code ?? "Round"}</p>
                        <p className="truncate text-xs text-muted-foreground">
                          {[r.tournamentName ?? "Casual", `${r.playerCount ?? 0} players`, r.holeCount ? `${r.holeCount} holes` : null]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </div>
                      <StatusDot tone={r.isComplete ? "muted" : "good"}>{r.isComplete ? "Finished" : "Playing"}</StatusDot>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel
            title={selectedRound ? selectedRound.name ?? "Players" : "Players"}
            className="xl:col-span-3"
            actions={
              selectedRound && canManage ? (
                <div className="flex items-center gap-2">
                  <Label className="text-xs text-muted-foreground">Starting hole</Label>
                  <Select value={startingHole} onValueChange={setStartingHole}>
                    <OpsSelectTrigger className="h-8 w-20 text-sm">
                      <SelectValue />
                    </OpsSelectTrigger>
                    <OpsSelectContent>
                      {Array.from({ length: 18 }, (_, i) => (
                        <SelectItem key={i + 1} value={String(i + 1)}>
                          {i + 1}
                        </SelectItem>
                      ))}
                    </OpsSelectContent>
                  </Select>
                </div>
              ) : null
            }
          >
            {!selectedRound ? (
              <EmptyState label="Pick a round." />
            ) : participantsQuery.isLoading ? (
              <LoadingState label="Loading…" />
            ) : participants.length === 0 ? (
              <EmptyState label="No players in this round." />
            ) : (
              <>
                {canManage ? (
                  <SelectionBar
                    count={playerSelection.selected.length}
                    total={participants.filter(playerSelection.canSelect).length}
                    allSelected={playerSelection.allSelected}
                    onToggleAll={playerSelection.toggleAll}
                    onClear={playerSelection.clear}
                  >
                    <BulkActionButton
                      rows={playerSelection.selected}
                      label="Validate"
                      done="validated"
                      variant="default"
                      description={`Starting hole ${startingHole}`}
                      rowLabel={(p) => [p.firstName, p.lastName].filter(Boolean).join(" ") || p.email || "Player"}
                      run={validate}
                      onDone={() => {
                        playerSelection.clear();
                        void participantsQuery.refetch();
                      }}
                    />
                  </SelectionBar>
                ) : null}
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-10" />
                      <TableHead>Player</TableHead>
                      <TableHead>Membership ID</TableHead>
                      <TableHead className="text-right">HCP</TableHead>
                      <TableHead className="text-right">Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {participants.map((p) => (
                      <TableRow key={p.accountId ?? p.email}>
                        <TableCell>
                          {playerSelection.canSelect(p) ? (
                            <Checkbox
                              aria-label="Select player"
                              checked={playerSelection.isSelected(p)}
                              onCheckedChange={(on) => playerSelection.toggle(p, on === true)}
                            />
                          ) : null}
                        </TableCell>
                        <TableCell className="text-foreground">
                          <AccountLink accountId={p.accountId}>{[p.firstName, p.lastName].filter(Boolean).join(" ") || p.email || "Player"}</AccountLink>
                        </TableCell>
                        <TableCell className="font-mono text-xs text-muted-foreground">{p.tybid ? `TYB/${p.tybid}` : "—"}</TableCell>
                        <TableCell className="text-right tabular-nums">{p.handicap ?? "—"}</TableCell>
                        <TableCell className="text-right">
                          {p.isValidated ? (
                            <StatusDot tone="good">Hole {p.startingHole ?? 1}</StatusDot>
                          ) : canManage && p.accountId ? (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={validateMutation.isPending}
                              onClick={() =>
                                validate(p)
                                  .then(() => {
                                    toast.success(`Starts at hole ${startingHole}`);
                                    void participantsQuery.refetch();
                                  })
                                  .catch((error) => toast.error(getErrorMessage(error, "Couldn't validate")))
                              }
                            >
                              {validateMutation.isPending ? <Loader2 className="size-3.5 animate-spin" /> : null}
                              Validate
                            </Button>
                          ) : (
                            <StatusDot tone="warn">Waiting</StatusDot>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </>
            )}
          </Panel>
        </div>
      ) : null}

      {tab === "course" ? (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-3 gap-3">
            <Metric label="On course" value={paceRows.filter((r) => !r.finished).length} />
            <Metric
              label="Slow"
              value={paceRows.filter((r) => r.stalled).length}
              tone={paceRows.some((r) => r.stalled) ? "warn" : "default"}
              sub={`No score in ${STALLED_MINUTES} min`}
            />
            <Metric label="Finished" value={paceRows.filter((r) => r.finished).length} />
          </div>
          <Panel
            title="Groups"
            actions={<StatusDot tone={live ? "good" : "muted"}>{live ? "Live" : "Not live"}</StatusDot>}
          >
            {pace.isLoading ? (
              <LoadingState label="Loading…" />
            ) : paceRows.length === 0 ? (
              <EmptyState label="No groups on the course." />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Group</TableHead>
                    <TableHead>Players</TableHead>
                    <TableHead>Position</TableHead>
                    <TableHead>Last score</TableHead>
                    <TableHead className="text-right">Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {paceRows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell className="text-foreground">{row.round.name ?? row.round.code ?? "Group"}</TableCell>
                      <TableCell className="max-w-56 truncate text-muted-foreground" title={row.names}>
                        {row.names || "—"}
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <span className="w-16 text-sm tabular-nums text-foreground">{row.finished ? "Done" : `Hole ${row.hole}`}</span>
                          <div className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
                            <div
                              className={cn("h-full rounded-full", row.finished ? "bg-muted-foreground" : row.stalled ? "bg-amber-500" : "bg-emerald-500")}
                              style={{ width: `${Math.min(100, Math.round((row.done / row.holeCount) * 100))}%` }}
                            />
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className="text-muted-foreground">{sinceLabel(row.last)}</TableCell>
                      <TableCell className="text-right">
                        <StatusDot tone={row.finished ? "muted" : row.stalled ? "warn" : "good"}>
                          {row.finished ? "Finished" : row.stalled ? "Slow" : "On pace"}
                        </StatusDot>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Panel>
        </div>
      ) : null}

      <OpsSheet
        open={pickingWalkInSlot}
        onOpenChange={setPickingWalkInSlot}
        title="Book walk-in"
        description={dateLabel}
      >
        {teeTimesQuery.isLoading ? <LoadingState label="Loading available times…" /> : teeTimesQuery.isError ? (
          <div role="alert" className="flex flex-wrap items-center gap-3 text-sm">
            Couldn’t load tee times.
            <Button size="sm" variant="outline" onClick={() => void teeTimesQuery.refetch()}>Retry</Button>
          </div>
        ) : walkInSlots.length === 0 ? <EmptyState label="No available tee times for this date." /> : (
          <ul className="divide-y divide-border">
            {walkInSlots.map((slot) => (
              <li key={slot.id}>
                <button type="button" className="flex w-full flex-wrap items-center justify-between gap-2 px-2 py-3 text-left text-sm hover:bg-muted" onClick={() => openBooking(slot)}>
                  <span className="font-medium tabular-nums">{slot.teeTime.slice(0, 5)}</span>
                  <TeeTimeBandBadges teeTime={slot} compact />
                  <span className="ml-auto text-xs text-muted-foreground">{slot.maxPlayers - (slot.currentPlayers ?? 0)} available</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </OpsSheet>

      {checkoutBooking ? (
        <BookingCheckoutSheet
          key={checkoutBooking.id}
          booking={checkoutBooking}
          golfer={bookerName(checkoutBooking)}
          canManage={canManage}
          onClose={() => setCheckoutId(null)}
          onVerified={refreshDay}
        />
      ) : null}

      <OpsFormDialog
        as="sheet"
        open={bookingTeeTime != null}
        onOpenChange={(open) => !open && setBookingTeeTime(null)}
        title="Walk-in checkout"
        description={
          bookingTeeTime
            ? `${format(new Date(`${bookingTeeTime.teeDate}T00:00:00`), "EEE d MMM")} at ${bookingTeeTime.teeTime.slice(0, 5)}`
            : undefined
        }
        onSubmit={submitBooking}
        submitLabel={quote ? `Charge wallet · ${naira(quote.total)}` : "Charge wallet"}
        submitDisabled={!golfer || !quote || quoteQuery.isFetching || quoteQuery.isError}
        isSubmitting={bookMutation.isPending}
      >
        <div className="grid gap-2">
          <Label className="text-xs font-medium text-muted-foreground">Golfer</Label>
          {golfer ? (
            <div className="flex items-center justify-between gap-3 rounded-lg border border-border px-3 py-2">
              <div className="min-w-0">
                <p className="truncate text-sm text-foreground">{golferName(golfer)}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {[golfer.membershipNumber, golfer.phoneNumber, golfer.email].filter(Boolean).join(" · ")}
                </p>
              </div>
              <Button type="button" variant="ghost" size="sm" onClick={() => setGolfer(null)}>
                Change
              </Button>
            </div>
          ) : (
            <>
              <SearchBox value={golferSearch} onChange={setGolferSearch} placeholder="Name, email, phone or Membership ID" className="sm:w-full" />
              {debouncedGolferSearch.length >= 2 ? (
                <ul className="max-h-64 divide-y divide-border overflow-y-auto rounded-lg border border-border">
                  {golferResults.isLoading ? (
                    <li className="px-3 py-2 text-sm text-muted-foreground">Searching…</li>
                  ) : (golferResults.data?.items ?? []).length === 0 ? (
                    <li className="px-3 py-2 text-sm text-muted-foreground">No golfer found.</li>
                  ) : (
                    (golferResults.data?.items ?? []).map((a) => (
                      <li key={a.id}>
                        <button type="button" onClick={() => setGolfer(a)} className="w-full px-3 py-2 text-left hover:bg-muted">
                          <p className="truncate text-sm text-foreground">{golferName(a)}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {[a.membershipNumber, a.phoneNumber, a.email].filter(Boolean).join(" · ")}
                          </p>
                        </button>
                      </li>
                    ))
                  )}
                </ul>
              ) : null}
            </>
          )}
        </div>
        <div className="grid gap-2">
          <Label className="text-xs font-medium text-muted-foreground">Players</Label>
          <Select value={bookingForm.players} onValueChange={(v) => setBookingForm((f) => ({ ...f, players: v }))}>
            <OpsSelectTrigger className="h-9 w-28 text-sm">
              <SelectValue />
            </OpsSelectTrigger>
            <OpsSelectContent>
              {[1, 2, 3, 4].map((n) => (
                <SelectItem key={n} value={String(n)}>
                  {n}
                </SelectItem>
              ))}
            </OpsSelectContent>
          </Select>
        </div>
        <div className="grid gap-2">
          <Label className="text-xs font-medium text-muted-foreground">Special requests (optional)</Label>
          <OpsInput
            value={bookingForm.specialRequests}
            onChange={(e) => setBookingForm((f) => ({ ...f, specialRequests: e.target.value }))}
            placeholder="e.g. Rental clubs"
          />
        </div>
        {isToday ? (
          <label className="flex items-center gap-2 text-sm text-foreground">
            <OpsCheckbox
              checked={bookingForm.autoCheckIn}
              onCheckedChange={(checked) => setBookingForm((f) => ({ ...f, autoCheckIn: checked === true }))}
            />
            Check in if the window is open
          </label>
        ) : null}
        {golfer ? (
          <div className="rounded-xl border border-border bg-muted/40 p-4">
            {quoteQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Working out the price…</p>
            ) : quoteQuery.isError ? (
              <p className="text-sm text-destructive">{getErrorMessage(quoteQuery.error, "Couldn't work out the price")}</p>
            ) : quote ? (
              <>
                <p className="text-xs font-medium text-muted-foreground">Total from TYB wallet</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">{naira(quote.total)}</p>
                <p className="mt-1 text-xs text-muted-foreground">{priceLines}</p>
              </>
            ) : null}
          </div>
        ) : null}
      </OpsFormDialog>

      <OpsFormDialog
        open={cancelTarget != null}
        onOpenChange={(open) => !open && setCancelTarget(null)}
        title="Cancel booking"
        description={cancelTarget ? `${bookerName(cancelTarget)} · ${cancelTarget.teeTime?.slice(0, 5) ?? ""}` : undefined}
        onSubmit={submitCancel}
        submitLabel={cancelRefund ? "Cancel and refund" : "Cancel"}
        isSubmitting={cancelMutation.isPending}
      >
        <div className="grid gap-2">
          <Label className="text-xs font-medium text-muted-foreground">Reason (the golfer sees this)</Label>
          <OpsInput value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="e.g. Club event" required />
        </div>
        <label className="flex items-start gap-2 text-sm text-foreground">
          <OpsCheckbox
            checked={cancelRefund}
            disabled={cancelQuote != null && !cancelQuote.is_paid}
            onCheckedChange={(checked) => setCancelRefund(checked === true)}
            className="mt-0.5"
          />
          <span>{cancelQuote && !cancelQuote.is_paid ? "Not paid, nothing to refund." : "Refund in full to their wallet"}</span>
        </label>
        <label className="flex items-start gap-2 text-sm text-foreground">
          <OpsCheckbox checked={cancelOverride} onCheckedChange={(checked) => setCancelOverride(checked === true)} className="mt-0.5" />
          <span>Allow even after check-in or tee-off</span>
        </label>
      </OpsFormDialog>

      <OpsFormDialog
        open={forceTarget != null}
        onOpenChange={(open) => !open && setForceTarget(null)}
        title="Check in anyway?"
        description={forceTarget?.why}
        onSubmit={submitForce}
        submitLabel="Check in"
        isSubmitting={checkInMutation.isPending}
      >
        <div className="grid gap-2">
          <Label className="text-xs font-medium text-muted-foreground">Reason (recorded)</Label>
          <OpsInput value={forceReason} onChange={(e) => setForceReason(e.target.value)} placeholder="e.g. Late, approved by captain" required />
        </div>
      </OpsFormDialog>

    </div>
  );
};
