"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { TextareaField } from "@/components/ui/form-fields";
import { getErrorMessage } from "@/lib/errors";

type BulkActionButtonProps<T> = {
  rows: T[];
  /** Button text, e.g. "Deactivate". The count is added. */
  label: string;
  /** Past tense for the result, e.g. "deactivated". */
  done: string;
  /** What happens, shown before anything runs. */
  description?: string;
  /** Names a row in the failure list. */
  rowLabel: (row: T) => string;
  /** One note for every row (e.g. a rejection reason), passed to `run`. */
  note?: { label: string; required?: boolean; placeholder?: string };
  run: (row: T, note: string) => Promise<unknown>;
  onDone?: () => void;
  variant?: "default" | "outline" | "destructive";
};

/**
 * A bulk action on the selected rows of a table: confirm, then run the
 * row's own action one row at a time (so the server checks each one), and
 * report which rows failed and why.
 */
export function BulkActionButton<T>({
  rows,
  label,
  done,
  description,
  rowLabel,
  run,
  note,
  onDone,
  variant = "outline",
}: BulkActionButtonProps<T>) {
  const [open, setOpen] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [noteText, setNoteText] = useState("");

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (note?.required && !noteText.trim()) {
      toast.error(`${note.label} is required.`);
      return;
    }
    const failed: string[] = [];
    for (let i = 0; i < rows.length; i++) {
      setProgress(i);
      try {
        await run(rows[i], noteText.trim());
      } catch (error) {
        failed.push(`${rowLabel(rows[i])}: ${getErrorMessage(error, "failed")}`);
      }
    }
    setProgress(null);
    setOpen(false);
    setNoteText("");
    const ok = rows.length - failed.length;
    if (failed.length === 0) {
      toast.success(`${ok} ${done}`);
    } else {
      toast.error(
        `${ok} ${done}, ${failed.length} failed: ${failed.slice(0, 5).join("; ")}${failed.length > 5 ? "…" : ""}`,
        { duration: 15000 },
      );
    }
    onDone?.();
  };

  return (
    <>
      <Button variant={variant} size="sm" onClick={() => setOpen(true)}>
        {label} ({rows.length})
      </Button>
      <AppFormDialog
        size="sm"
        tone={variant === "destructive" ? "danger" : "primary"}
        open={open}
        onOpenChange={(next) => {
          if (progress === null) setOpen(next);
        }}
        title={`${label} ${rows.length} ${rows.length === 1 ? "item" : "items"}?`}
        description={description}
        onSubmit={submit}
        submitLabel={progress === null ? label : `Working… ${progress + 1}/${rows.length}`}
        isSubmitting={progress !== null}
      >
        <ul className="max-h-48 space-y-1 overflow-y-auto text-sm text-muted-foreground">
          {rows.slice(0, 50).map((row, i) => (
            <li key={i}>{rowLabel(row)}</li>
          ))}
          {rows.length > 50 ? <li>…and {rows.length - 50} more</li> : null}
        </ul>
        {note ? (
          <TextareaField
            label={note.label}
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            placeholder={note.placeholder}
            required={note.required}
            rows={3}
          />
        ) : null}
      </AppFormDialog>
    </>
  );
}
