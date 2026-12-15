"use client";

import { useState, type ReactNode } from "react";

import { ConfirmShell } from "@/components/ui/app-dialog";
import { getErrorMessage } from "@/lib/errors";

export type ConfirmRequest = {
  title: string;
  description?: ReactNode;
  confirmLabel?: string;
  tone?: "primary" | "danger";
  onConfirm: () => void | Promise<unknown>;
};

type ConfirmDialogProps = {
  request: ConfirmRequest | null;
  onClose: () => void;
  busy?: boolean;
};

export function ConfirmDialog({ request, onClose, busy }: ConfirmDialogProps) {
  return request ? <PendingConfirmation request={request} onClose={onClose} busy={busy} /> : null;
}

function PendingConfirmation({ request, onClose, busy }: Omit<ConfirmDialogProps, "request"> & { request: ConfirmRequest }) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const pending = busy || submitting;

  async function submit() {
    if (pending) return;
    setSubmitting(true);
    setError("");
    try {
      await request.onConfirm();
      onClose();
    } catch (cause) {
      setError(getErrorMessage(cause, "Couldn't complete this action. Try again."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ConfirmShell
      open
      onOpenChange={(open) => { if (!open) onClose(); }}
      title={request.title}
      description={request.description}
      confirmLabel={request.confirmLabel ?? "Delete"}
      tone={request.tone ?? "danger"}
      busy={pending}
      error={error}
      onConfirm={() => void submit()}
    />
  );
}

export function useConfirm() {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  return {
    confirm: setRequest,
    dialogProps: { request, onClose: () => setRequest(null) },
  };
}
