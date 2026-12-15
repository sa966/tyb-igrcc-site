"use client";

import { AppFormDialog, AppSheet } from "@/components/ui/app-dialog";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { SelectTrigger, SelectContent } from "@/components/ui/select";
import { cn } from "@/lib/utils";

/**
 * "Ops" form-control skins for the starter desk -- thin wrappers around the
 * shared shadcn primitives that dial back the default rounded-xl/shadow/glow
 * styling to a subtler rounded-md, borders-only look, so the rest of the
 * admin app (which still uses the more decorative defaults) is untouched.
 * Kept alongside components/ops/panel.tsx.
 */

export function OpsButton({
  className,
  ...props
}: React.ComponentProps<typeof Button>) {
  return (
    <Button
      className={cn("rounded-md shadow-none active:scale-100", className)}
      {...props}
    />
  );
}

export function OpsInput({
  className,
  ...props
}: React.ComponentProps<typeof Input>) {
  return (
    <Input
      // Placeholder text is a hint, not content -- keep it faint so it
      // never competes with an actual typed value or a filled label.
      className={cn("rounded-md shadow-none placeholder:text-muted-foreground/40", className)}
      {...props}
    />
  );
}

export function OpsCheckbox({
  className,
  ...props
}: React.ComponentProps<typeof Checkbox>) {
  return (
    <Checkbox className={cn("rounded-md", className)} {...props} />
  );
}

export function OpsSelectTrigger({
  className,
  ...props
}: React.ComponentProps<typeof SelectTrigger>) {
  return (
    <SelectTrigger
      className={cn("rounded-md shadow-none", className)}
      {...props}
    />
  );
}

export function OpsSelectContent({
  className,
  sideOffset = 4,
  ...props
}: React.ComponentProps<typeof SelectContent>) {
  return (
    <SelectContent
      // Radix already flips between bottom/top placement based on available
      // viewport height (its default collision handling) -- the "popover"
      // look people notice is the elevated shadow-md card styling, so we
      // drop that in favor of a flat dropdown-list feel that reads as an
      // extension of the trigger rather than a floating card.
      sideOffset={sideOffset}
      className={cn("rounded-md shadow-none", className)}
      {...props}
    />
  );
}

type OpsFormDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
  submitLabel?: string;
  cancelLabel?: string;
  isSubmitting?: boolean;
  submitDisabled?: boolean;
  size?: "md" | "lg" | "xl";
  as?: "dialog" | "sheet";
};

/** A short form in a centred dialog — same look as AppFormDialog. */
export function OpsFormDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  onSubmit,
  submitLabel = "Save",
  cancelLabel = "Cancel",
  isSubmitting,
  submitDisabled,
  size = "md",
  as = "dialog",
}: OpsFormDialogProps) {
  return (
    <AppFormDialog
      as={as}
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={description}
      onSubmit={onSubmit}
      submitLabel={submitLabel}
      cancelLabel={cancelLabel}
      isSubmitting={isSubmitting}
      submitDisabled={submitDisabled}
      size={size}
    >
      {children}
    </AppFormDialog>
  );
}

type OpsSheetProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  headerActions?: React.ReactNode;
  widthClassName?: string;
};

export function OpsSheet({ widthClassName, ...sheet }: OpsSheetProps) {
  return <AppSheet {...sheet} contentClassName={widthClassName} />;
}
