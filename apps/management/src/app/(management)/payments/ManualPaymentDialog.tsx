"use client";

import type { FormEvent } from "react";
import { toast } from "sonner";

import type { PaymentType } from "@/api/schemas/payment.schema";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateManualPayment } from "@/hooks/api/use-payments";
import { getErrorMessage } from "@/lib/errors";

const MANUAL_PAYMENT_METHODS = [
  { value: "bank", label: "Bank transfer" },
  { value: "cash", label: "Cash" },
  { value: "card", label: "Card terminal" },
  { value: "other", label: "Other" },
];

const SELECT_CLASS_NAME = "h-10 w-full rounded-md border border-input bg-card px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60";

export function ManualPaymentDialog({
  paymentTypes,
  loadingTypes,
  typesError,
  onRetryTypes,
  onClose,
}: {
  paymentTypes: PaymentType[];
  loadingTypes: boolean;
  typesError: boolean;
  onRetryTypes: () => void;
  onClose: () => void;
}) {
  const mutation = useCreateManualPayment();
  const typesUnavailable = loadingTypes || typesError || paymentTypes.length === 0;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (mutation.isPending || typesUnavailable) return;
    const form = new FormData(event.currentTarget);

    mutation.mutate(
      {
        amount: Number(form.get("amount")),
        paymentTypeId: String(form.get("paymentType")),
        method: String(form.get("method")),
        currency: String(form.get("currency")).trim().toUpperCase() || "NGN",
        notes: String(form.get("notes")).trim() || undefined,
      },
      {
        onSuccess: () => {
          toast.success("Payment recorded");
          onClose();
        },
      },
    );
  };

  return (
    <AppFormDialog
      open
      onOpenChange={(open) => {
        if (!open && !mutation.isPending) onClose();
      }}
      title="Record manual payment"
      description="Enter a payment you’ve already received."
      onSubmit={handleSubmit}
      submitLabel={mutation.isPending ? "Recording…" : "Record payment"}
      isSubmitting={mutation.isPending}
      submitDisabled={typesUnavailable}
      showCloseButton={!mutation.isPending}
    >
      <fieldset disabled={mutation.isPending} className="min-w-0 space-y-4">
        <div className="grid grid-cols-[minmax(0,1fr)_5rem] gap-3">
          <div className="grid gap-2">
            <Label htmlFor="manual-payment-amount">Amount</Label>
            <Input id="manual-payment-amount" name="amount" type="number" inputMode="decimal" min="0.01" step="0.01" required />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="manual-payment-currency">Currency</Label>
            <Input id="manual-payment-currency" name="currency" defaultValue="NGN" maxLength={3} pattern="[A-Za-z]{3}" title="Three-letter currency code" className="uppercase" />
          </div>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="manual-payment-type">Payment type</Label>
          <select id="manual-payment-type" name="paymentType" className={SELECT_CLASS_NAME} defaultValue="" required disabled={typesUnavailable}>
            <option value="" disabled>{loadingTypes ? "Loading payment types…" : "Select payment type"}</option>
            {paymentTypes.map((type) => (
              <option key={type.id} value={type.id}>{type.name ?? type.code}</option>
            ))}
          </select>
          {typesError ? (
            <div role="alert" className="text-sm text-destructive">
              Couldn’t load payment types.{" "}
              <button type="button" className="font-medium underline underline-offset-2" onClick={onRetryTypes}>Retry</button>
            </div>
          ) : !loadingTypes && paymentTypes.length === 0 ? (
            <p role="status" className="text-sm text-muted-foreground">No payment types available.</p>
          ) : null}
        </div>
        <div className="grid gap-2">
          <Label htmlFor="manual-payment-method">How it was paid</Label>
          <select id="manual-payment-method" name="method" className={SELECT_CLASS_NAME} defaultValue="" required>
            <option value="" disabled>Select payment method</option>
            {MANUAL_PAYMENT_METHODS.map((method) => (
              <option key={method.value} value={method.value}>{method.label}</option>
            ))}
          </select>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="manual-payment-notes">Notes <span className="font-normal text-muted-foreground">(optional)</span></Label>
          <textarea id="manual-payment-notes" name="notes" rows={3} className="rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" />
        </div>
      </fieldset>
      {mutation.isError ? (
        <p role="alert" className="rounded-md border border-destructive/25 bg-destructive/5 px-3 py-2 text-sm text-destructive">
          {getErrorMessage(mutation.error, "Couldn’t record the payment.")}
        </p>
      ) : null}
    </AppFormDialog>
  );
}
