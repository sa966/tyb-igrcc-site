"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, CreditCard } from "lucide-react";

import { getSubscriptionCheckoutOptions, startSubscriptionCheckout, verifySubscriptionCheckout, type SubscriptionCheckout } from "@/api/agents/membership";
import { OpsCheckbox, OpsSheet } from "@/components/ops/controls";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/errors";

import { formatCurrency } from "../utils";

function readCheckout(key: string): SubscriptionCheckout | null {
  try {
    const value = sessionStorage.getItem(key);
    return value ? JSON.parse(value) as SubscriptionCheckout : null;
  } catch {
    return null;
  }
}

export function SubscriptionCheckoutSheet({
  accountId, clerkId, memberName, onClose,
}: {
  accountId: string;
  clerkId: string;
  memberName: string;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const storageKey = `tyb:membership-checkout:${clerkId}:${accountId}`;
  const [checkout, setCheckout] = useState(() => readCheckout(storageKey));
  const [yearSelection, setYearSelection] = useState<number[] | null>(null);
  const [paymentStatus, setPaymentStatus] = useState<string | null>(null);
  const options = useQuery({
    queryKey: ["management", "memberships", "checkout-options", accountId],
    queryFn: () => getSubscriptionCheckoutOptions(accountId),
    enabled: !checkout,
  });
  const quote = options.data;
  const years = (yearSelection ?? (quote ? [quote.defaultYear] : []))
    .filter((year) => quote?.payableYears.includes(year));
  const attemptKeyFor = (selected: number[]) => `${storageKey}:${[...selected].sort().join("-")}`;
  const start = useMutation({
    mutationFn: () => {
      const attemptKey = attemptKeyFor(years);
      const checkoutKey = sessionStorage.getItem(attemptKey) ?? crypto.randomUUID();
      sessionStorage.setItem(attemptKey, checkoutKey);
      return startSubscriptionCheckout(accountId, years, checkoutKey);
    },
    onSuccess: (next) => {
      setCheckout(next);
      sessionStorage.setItem(storageKey, JSON.stringify(next));
    },
  });
  const verify = useMutation({
    mutationFn: (reference: string) => verifySubscriptionCheckout(accountId, reference),
    onSuccess: async (status) => {
      setPaymentStatus(status);
      if (["completed", "success", "successful", "paid", "refunded", "reversed"].includes(status)) {
        sessionStorage.removeItem(storageKey);
        if (checkout) sessionStorage.removeItem(attemptKeyFor(checkout.years));
        await queryClient.invalidateQueries({ queryKey: ["management", "memberships"] });
      }
    },
  });
  const paid = ["completed", "success", "successful", "paid"].includes(paymentStatus ?? "");
  const refunded = ["refunded", "reversed", "refund_pending"].includes(paymentStatus ?? "");
  const failed = ["failed", "abandoned", "cancelled", "expired"].includes(paymentStatus ?? "");
  const busy = start.isPending || verify.isPending;
  const error = start.error ?? verify.error ?? options.error;

  return (
    <OpsSheet
      open
      onOpenChange={(open) => { if (!open && !busy) onClose(); }}
      title="Subscription checkout"
      description={memberName}
      footer={
        <>
          <Button variant="outline" disabled={busy} onClick={onClose}>{paid ? "Done" : "Close"}</Button>
          {checkout && !paid && !refunded ? (
            <Button disabled={busy} onClick={() => verify.mutate(checkout.paymentReference)}>
              {verify.isPending ? "Checking…" : "Verify payment"}
            </Button>
          ) : !checkout ? (
            <Button disabled={busy || options.isFetching || !quote?.canPay || !years.length} onClick={() => start.mutate()}>
              {start.isPending ? "Preparing…" : "Prepare Paystack checkout"}
            </Button>
          ) : null}
        </>
      }
    >
      {checkout ? (
        <div className="space-y-4">
          <div className="rounded-xl border bg-muted/40 p-5">
            <p className="text-sm text-muted-foreground">Annual subscription · {checkout.years.join(", ")}</p>
            <p className="mt-2 text-3xl font-semibold tabular-nums">{formatCurrency(checkout.totalAmount)}</p>
            <p className="mt-2 break-all text-xs text-muted-foreground">{checkout.paymentReference}</p>
          </div>
          {paid ? <p role="status" className="font-medium text-emerald-700">Payment confirmed.</p> : refunded ? (
            <p role="status" className="font-medium">{paymentStatus === "refund_pending" ? "Refund pending." : "Payment refunded."}</p>
          ) : (
            <>
              <Button asChild variant="outline">
                <a href={checkout.authorizationUrl} target="_blank" rel="noopener noreferrer">
                  <CreditCard /> Open Paystack <ArrowUpRight />
                </a>
              </Button>
              <p className="text-sm text-muted-foreground">Complete payment in the Paystack tab, then verify it here.</p>
              {paymentStatus ? (
                <p role="status" className="text-sm font-medium">
                  {failed ? "Paystack reported an incomplete payment." : "Payment is still pending."}
                </p>
              ) : null}
              {failed ? (
                <Button variant="ghost" disabled={busy} onClick={() => {
                  sessionStorage.removeItem(storageKey);
                  sessionStorage.removeItem(attemptKeyFor(checkout.years));
                  setPaymentStatus(null);
                  setCheckout(null);
                  verify.reset();
                }}>
                  Start a new checkout
                </Button>
              ) : null}
            </>
          )}
        </div>
      ) : options.isPending ? (
        <p className="text-sm text-muted-foreground">Loading subscription options…</p>
      ) : quote && !quote.canPay ? (
        <p className="rounded-lg border p-4 text-sm">{quote.reason ?? "No subscription years are available for payment."}</p>
      ) : quote ? (
        <div className="space-y-4">
          <fieldset className="rounded-xl border px-4 pb-2">
            <legend className="px-1 text-sm font-medium">{quote.plan?.name ?? "Annual subscription"} · select years</legend>
            {quote.payableYears.map((year) => (
              <label key={year} className="flex items-center justify-between gap-4 border-b py-3 text-sm last:border-0">
                <span className="flex items-center gap-3">
                  <OpsCheckbox checked={years.includes(year)} disabled={busy} onCheckedChange={(checked) => {
                    setYearSelection(checked === true ? [...years, year] : years.filter((value) => value !== year));
                  }} />
                  {year} {quote.outstandingYears.includes(year) ? <span className="text-xs text-muted-foreground">Outstanding</span> : null}
                </span>
                <span className="tabular-nums">{formatCurrency(quote.annualFee)}</span>
              </label>
            ))}
          </fieldset>
          <div className="flex items-center justify-between gap-4 rounded-xl bg-muted/50 p-4">
            <span className="text-sm font-medium">Total due</span>
            <strong className="text-xl tabular-nums">{formatCurrency((quote.annualFee ?? 0) * years.length)}</strong>
          </div>
        </div>
      ) : null}
      {error ? (
        <div className="mt-4 space-y-2">
          <p role="alert" className="text-sm text-destructive">{getErrorMessage(error, "Couldn’t complete the checkout.")}</p>
          {options.isError ? <Button size="sm" variant="outline" onClick={() => void options.refetch()}>Retry</Button> : null}
        </div>
      ) : null}
    </OpsSheet>
  );
}
