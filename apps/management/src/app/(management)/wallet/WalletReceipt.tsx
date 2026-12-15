"use client";

import { Printer, X } from "lucide-react";

import { APP_STRINGS } from "@/constants/app-strings";
import type { Account } from "@/api/schemas/accounts.schema";
import type { WalletCreditData } from "@/api/schemas/wallet.schema";
import {
  accountDisplayName,
  formatCurrency,
  formatDateTime,
  truncateId,
} from "./wallet-utils";

type WalletReceiptProps = {
  credit: WalletCreditData | null;
  golfer: Account | null;
  creditedBy: string | null;
  open: boolean;
  onClose: () => void;
};

const PRINT_STYLES = `
@media print {
  body * { visibility: hidden !important; }
  #wallet-receipt, #wallet-receipt * { visibility: visible !important; }
  #wallet-receipt {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    width: 100% !important;
    max-height: none !important;
    overflow: visible !important;
    margin: 0 !important;
    border: none !important;
    border-radius: 0 !important;
    box-shadow: none !important;
  }
}
`;

const LabelRow = ({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
}) => (
  <div className="flex items-start justify-between gap-4 py-1.5">
    <span className="shrink-0 text-muted-foreground">{label}</span>
    <span
      className={`text-right ${mono ? "font-mono text-xs tracking-tight" : ""} text-foreground`}
    >
      {value}
    </span>
  </div>
);

const Divider = () => <div className="border-t border-dashed border-muted-foreground/40" />;

export function WalletReceipt({
  credit,
  golfer,
  creditedBy,
  open,
  onClose,
}: WalletReceiptProps) {
  if (!open || !credit || !golfer) return null;

  const amount = credit.transaction?.amount ?? 0;
  const caption = credit.transaction?.notes ?? "";
  const createdAt = credit.transaction?.created_at;
  const balanceAfter = credit.balance ?? credit.transaction?.balance_after ?? 0;
  const currency = credit.currency ?? "NGN";

  return (
    <>
      <style>{PRINT_STYLES}</style>
      <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/35 p-4">
        <div className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-lg border border-border bg-card shadow-xl">
          <div className="flex items-center justify-between border-b border-border px-5 py-3">
            <p className="text-sm font-medium text-foreground">Credit receipt</p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-2 rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground transition hover:bg-muted"
              >
                <Printer className="h-3.5 w-3.5" />
                Print
              </button>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close receipt"
                className="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition hover:bg-muted hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div
            id="wallet-receipt"
            className="min-h-0 flex-1 overflow-y-auto bg-white p-6 text-sm"
          >
            <div className="flex flex-col gap-5">
              <header className="flex flex-col items-center gap-1 text-center">
                <p className="text-base font-semibold tracking-tight text-foreground">
                  {APP_STRINGS.organizationFullName}
                </p>
                <p className="text-xs uppercase tracking-widest text-muted-foreground">
                  Wallet credit receipt
                </p>
              </header>

              <div className="flex items-center justify-between rounded-lg bg-muted/60 px-4 py-3">
                <div className="flex flex-col gap-0.5">
                  <span className="text-xs text-muted-foreground">Receipt no.</span>
                  <span className="font-mono text-sm font-medium text-foreground">
                    {credit.payment_reference ?? "—"}
                  </span>
                </div>
                <div className="flex flex-col items-end gap-0.5">
                  <span className="text-xs text-muted-foreground">Amount credited</span>
                  <span className="text-lg font-semibold text-foreground">
                    {formatCurrency(amount, currency)}
                  </span>
                </div>
              </div>

              <div className="flex flex-col">
                <LabelRow label="Date" value={formatDateTime(createdAt)} />
                <LabelRow label="Golfer" value={accountDisplayName(golfer)} />
                <LabelRow label="Email" value={golfer.email ?? "—"} />
                <LabelRow
                  label="Membership ID"
                  value={golfer.membershipNumber ?? "Not assigned"}
                  mono
                />
                <LabelRow label="Credited by" value={creditedBy ?? "—"} />
              </div>

              <Divider />

              <div className="flex flex-col gap-2">
                <span className="text-xs uppercase tracking-widest text-muted-foreground">
                  Caption
                </span>
                <p className="rounded-md border border-border bg-background px-3 py-2 text-foreground">
                  {caption || "Wallet credit (admin)"}
                </p>
              </div>

              <Divider />

              <div className="flex flex-col">
                <LabelRow label="New wallet balance" value={formatCurrency(balanceAfter, currency)} />
                <LabelRow label="Transaction ID" value={truncateId(credit.transaction?.id)} mono />
              </div>

              <p className="text-center text-xs text-muted-foreground">
                Thank you — this credit is available in the golfer&apos;s wallet for booking tee
                times and other club services.
              </p>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}