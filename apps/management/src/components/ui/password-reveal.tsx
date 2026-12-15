"use client";

import { Copy } from "lucide-react";
import { toast } from "sonner";

import { OpsButton, OpsInput } from "@/components/ops/controls";

/** A new password shown once: read-only field, Copy button, and the "only time it is shown" note. */
export function PasswordReveal({ password, note }: { password: string; note: string }) {
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(password);
      toast.success("Password copied");
    } catch {
      toast.error("Couldn't copy; select the password and copy it by hand");
    }
  };
  return (
    <>
      <div className="flex items-center gap-2">
        <OpsInput readOnly value={password} aria-label="New password" className="font-mono" onFocus={(e) => e.target.select()} />
        <OpsButton type="button" variant="outline" onClick={() => void copy()}>
          <Copy className="size-4" /> Copy
        </OpsButton>
      </div>
      <p className="text-sm text-amber-700">{note}</p>
    </>
  );
}
