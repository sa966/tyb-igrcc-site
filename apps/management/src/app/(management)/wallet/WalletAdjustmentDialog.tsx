"use client";

import { useState } from "react";
import { toast } from "sonner";

import type { WalletCreditData } from "@/api/schemas/wallet.schema";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreditWallet, useDebitWallet } from "@/hooks/api/use-wallet";
import { getErrorMessage } from "@/lib/errors";

export function WalletAdjustmentDialog({ accountId, accountName, kind, onClose, onCredit }: {
  accountId: string;
  accountName: string;
  kind: "credit" | "debit";
  onClose: () => void;
  onCredit?: (receipt: WalletCreditData) => void;
}) {
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const credit = useCreditWallet();
  const debit = useDebitWallet();
  const isCredit = kind === "credit";
  const label = isCredit ? "Credit wallet" : "Debit wallet";

  const submit = async () => {
    const value = Number(amount);
    if (!Number.isFinite(value) || value <= 0) {
      toast.error("Enter an amount greater than zero");
      return;
    }
    const payload = { accountId, amount: value, caption: note.trim() || undefined };
    try {
      if (isCredit) {
        const receipt = await credit.mutateAsync(payload);
        onCredit?.(receipt);
      } else {
        await debit.mutateAsync(payload);
      }
      toast.success(isCredit ? "Wallet credited" : "Wallet debited");
      onClose();
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <AppFormDialog
      open
      onOpenChange={(open) => { if (!open) onClose(); }}
      title={label}
      description={accountName}
      submitLabel={label}
      isSubmitting={credit.isPending || debit.isPending}
      onSubmit={() => void submit()}
    >
      <div className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="wallet-adjustment-amount">Amount (₦)</Label>
          <Input id="wallet-adjustment-amount" type="number" min="0.01" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0.00" required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="wallet-adjustment-note">Note (optional)</Label>
          <Input id="wallet-adjustment-note" value={note} onChange={(event) => setNote(event.target.value)} maxLength={280} />
          <p className="text-xs text-muted-foreground">The golfer can see this note in their wallet history.</p>
        </div>
      </div>
    </AppFormDialog>
  );
}
