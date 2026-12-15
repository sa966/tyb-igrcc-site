"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Label } from "@/components/ui/label";
import { OpsButton, OpsCheckbox, OpsFormDialog, OpsInput } from "@/components/ops/controls";
import type { MemberPricedSeat, StarterBooking } from "@/api/schemas/tee-times.schema";
import { useCollectSeatDifference } from "@/hooks/api/use-tee-times";
import { getErrorMessage } from "@/lib/errors";

const naira = (value?: number | null) =>
  value == null
    ? "—"
    : new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN", maximumFractionDigits: 0 }).format(value);

/**
 * Seats on a booking priced at the member rate for a named co-player. The
 * starter ticks "Present?" when that member is here; if not, they collect
 * the difference (non-member minus member price for the seat).
 */
export function MemberSeats({ booking, readOnly = false }: { booking: StarterBooking; readOnly?: boolean }) {
  const seats = booking.memberPricedSeats ?? [];
  const [present, setPresent] = useState<Record<number, boolean>>({});
  const [target, setTarget] = useState<MemberPricedSeat | null>(null);
  const [note, setNote] = useState("");
  const collect = useCollectSeatDifference();

  if (!seats.length || booking.bookingStatus?.toLowerCase() === "cancelled") return null;

  const open = (seat: MemberPricedSeat) => {
    setNote("");
    setTarget(seat);
  };

  const submit = () => {
    if (!target) return;
    collect.mutate(
      { bookingId: booking.id, input: { position: target.position, note: note.trim() || undefined } },
      {
        onSuccess: (result) => {
          toast.success(`Charged ${naira(result.amount)} to the booker's wallet for seat ${target.position}`);
          setTarget(null);
        },
        onError: (error: unknown) => toast.error(getErrorMessage(error, "Couldn't record the difference")),
      },
    );
  };

  return (
    <div className="mt-2 rounded-md border border-primary/10 bg-muted/40">
      <ul className="divide-y divide-primary/10">
        {seats.map((seat) => {
          const id = `seat-present-${booking.id}-${seat.position}`;
          return (
            <li key={seat.position} className="flex flex-wrap items-center gap-2 px-2 py-1.5 text-xs">
              <span className="min-w-0 flex-1 text-foreground">
                Seat {seat.position} · <strong>{seat.member_name}</strong>
                <span className="text-muted-foreground"> · member rate {naira(seat.member_price)}</span>
              </span>
              {seat.difference_collected ? (
                <span className="font-mono text-[11px] text-primary">
                  Difference {naira(seat.collection?.amount ?? seat.difference)} charged to the booker&apos;s wallet
                </span>
              ) : (
                <>
                  <span className="flex items-center gap-1.5">
                    <OpsCheckbox
                      id={id}
                      checked={Boolean(present[seat.position])}
                      onCheckedChange={(value) => setPresent((prev) => ({ ...prev, [seat.position]: value === true }))}
                    />
                    <Label htmlFor={id} className="text-xs">
                      Present?
                    </Label>
                  </span>
                  {!readOnly && !present[seat.position] && (
                    <OpsButton
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs"
                      onClick={() => open(seat)}
                      disabled={collect.isPending}
                    >
                      Charge {naira(seat.difference)} to wallet
                    </OpsButton>
                  )}
                </>
              )}
            </li>
          );
        })}
      </ul>

      <OpsFormDialog
        open={target != null}
        onOpenChange={(isOpen) => {
          if (!isOpen) setTarget(null);
        }}
        title="Charge the booker's wallet"
        description={
          target
            ? `Seat ${target.position} (${target.member_name}): ${naira(target.difference)} from the booker's wallet`
            : undefined
        }
        onSubmit={submit}
        submitLabel={target ? `Charge ${naira(target.difference)}` : "Charge"}
        isSubmitting={collect.isPending}
      >
        <div className="space-y-1.5">
          <Label htmlFor="seat-difference-note" className="text-xs">
            Note (optional)
          </Label>
          <OpsInput
            id="seat-difference-note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="e.g. Played with a guest instead"
            className="h-9 text-sm"
          />
        </div>
      </OpsFormDialog>
    </div>
  );
}
