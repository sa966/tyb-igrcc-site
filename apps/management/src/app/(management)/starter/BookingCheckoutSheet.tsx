"use client";

import { useMutation } from "@tanstack/react-query";
import { CreditCard, RefreshCw } from "lucide-react";

import { verifyStarterBookingPayment } from "@/api/agents/tee-times";
import type { StarterBooking } from "@/api/schemas/tee-times.schema";
import { OpsSheet } from "@/components/ops/controls";
import { StatusDot } from "@/components/ops/page-kit";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/errors";

const money = new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN" });

function paymentStatus(booking: StarterBooking, verifiedStatus?: string) {
  const status = (verifiedStatus ?? booking.paymentStatus ?? "").toLowerCase();
  if (["completed", "success", "successful", "paid"].includes(status)) return { label: "Paid", tone: "good" } as const;
  if (["refunded", "reversed"].includes(status)) return { label: "Refunded", tone: "muted" } as const;
  if (status === "refund_pending") return { label: "Refund pending", tone: "warn" } as const;
  if (["failed", "abandoned", "cancelled", "expired"].includes(status)) return { label: "Payment failed", tone: "bad" } as const;
  return { label: status ? "Payment pending" : "Unpaid", tone: "warn" } as const;
}

export function BookingCheckoutSheet({
  booking, golfer, canManage, onClose, onVerified,
}: {
  booking: StarterBooking;
  golfer: string;
  canManage: boolean;
  onClose: () => void;
  onVerified: () => void;
}) {
  const verify = useMutation({
    mutationFn: () => verifyStarterBookingPayment(booking.id),
    onSuccess: onVerified,
  });
  const status = paymentStatus(booking, verify.data);
  const canVerify = canManage && booking.paymentProvider === "paystack" && !booking.isManual
    && ["Payment pending", "Unpaid", "Payment failed"].includes(status.label);
  const method = booking.isManual ? "Recorded payment"
    : booking.paymentProvider === "wallet" ? "TYB wallet"
    : booking.paymentProvider === "paystack" ? "Paystack"
    : booking.paymentProvider ?? "—";

  return (
    <OpsSheet
      open
      onOpenChange={(open) => { if (!open && !verify.isPending) onClose(); }}
      title="Booking checkout"
      description={golfer}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={verify.isPending}>Close</Button>
          {canVerify ? (
            <Button onClick={() => verify.mutate()} disabled={verify.isPending}>
              <RefreshCw className={verify.isPending ? "animate-spin" : undefined} />
              {verify.isPending ? "Checking Paystack…" : "Check Paystack payment"}
            </Button>
          ) : null}
        </>
      }
    >
      <div className="rounded-xl border bg-muted/40 p-5">
        <div className="flex items-center justify-between gap-3">
          <span className="flex items-center gap-2 text-sm text-muted-foreground"><CreditCard className="size-4" /> Booking total</span>
          <StatusDot tone={status.tone}>{status.label}</StatusDot>
        </div>
        <p className="mt-3 text-3xl font-semibold tabular-nums">{booking.totalPrice == null ? "—" : money.format(booking.totalPrice)}</p>
      </div>
      <dl className="mt-4 divide-y text-sm">
        {([
          ["Tee time", [booking.teeDate, booking.teeTime?.slice(0, 5)].filter(Boolean).join(" · ")],
          ["Players", booking.playersCount ?? 1],
          ["Payment method", method],
          ["Booking reference", booking.bookingReference],
          ["Payment reference", booking.paymentReference],
        ] as const).map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 py-3">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="break-all text-right font-medium">{value || "—"}</dd>
          </div>
        ))}
      </dl>
      {verify.isSuccess ? <p role="status" className="mt-3 text-sm">{status.label} · status checked with Paystack.</p> : null}
      {verify.isError ? <p role="alert" className="mt-3 text-sm text-destructive">{getErrorMessage(verify.error, "Couldn’t check the payment. Try again.")}</p> : null}
    </OpsSheet>
  );
}
