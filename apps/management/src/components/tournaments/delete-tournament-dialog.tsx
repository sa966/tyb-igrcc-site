"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ConfirmShell } from "@/components/ui/app-dialog";
import { OpsInput } from "@/components/ops/controls";
import { useDeleteTournament } from "@/hooks/api/use-tournaments";
import { getErrorMessage } from "@/lib/errors";

export type TournamentToDelete = { id: string; name: string };

type Props = {
  tournament: TournamentToDelete | null;
  onClose: () => void;
  onDeleted?: () => void;
};

/**
 * Permanently deletes a tournament with everything attached to it. The name
 * must be typed to enable the button: there is no undo.
 */
export function DeleteTournamentDialog({ tournament, onClose, onDeleted }: Props) {
  const [typed, setTyped] = useState("");
  const deleteMutation = useDeleteTournament();

  useEffect(() => {
    setTyped("");
  }, [tournament?.id]);

  const name = tournament?.name ?? "";
  const matches = typed.trim() === name.trim() && name.trim().length > 0;

  const confirm = async () => {
    if (!tournament || !matches) return;
    try {
      await deleteMutation.mutateAsync(tournament.id);
      toast.success(`Deleted ${tournament.name}`);
      onClose();
      onDeleted?.();
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't delete the tournament"));
    }
  };

  return (
    <ConfirmShell
      open={Boolean(tournament)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      tone="danger"
      title="Delete tournament?"
      description={
        <>
          <strong className="text-foreground">{name}</strong> and everything in it is deleted for good.
        </>
      }
      confirmLabel="Delete tournament"
      busy={deleteMutation.isPending}
      confirmDisabled={!matches}
      onConfirm={() => void confirm()}
    >
      <label className="block text-sm text-foreground">
        Type the tournament name to confirm
        <OpsInput
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          placeholder={name}
          autoFocus
          className="mt-1.5"
        />
      </label>
    </ConfirmShell>
  );
}
