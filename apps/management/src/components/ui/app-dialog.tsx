"use client";

import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { AlertTriangle, ChevronDown, Loader2, X } from "lucide-react";

import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "./dialog";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetTitle } from "./sheet";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const AppDialogClose = DialogClose;

type ActionVariant = "primary" | "secondary" | "ghost" | "danger";

const BUTTON_VARIANT = {
  primary: "default",
  secondary: "outline",
  ghost: "ghost",
  danger: "destructive",
} as const;

/** A dialog/page action button: the admin's Button with a busy spinner. */
function AppDialogActionButton({
  className,
  variant = "primary",
  loading,
  children,
  disabled,
  type = "button",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ActionVariant; loading?: boolean }) {
  return (
    <Button
      type={type}
      variant={BUTTON_VARIANT[variant]}
      className={className}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
      {children}
    </Button>
  );
}

const SHEET_WIDTH = {
  sm: "sm:max-w-md",
  md: "sm:max-w-lg",
  lg: "sm:max-w-xl",
  xl: "sm:max-w-2xl",
  "2xl": "sm:max-w-3xl",
  "3xl": "sm:max-w-4xl",
} as const;

const DIALOG_WIDTH = {
  sm: "sm:max-w-md",
  md: "sm:max-w-lg",
  lg: "sm:max-w-xl",
  xl: "sm:max-w-3xl",
  "2xl": "sm:max-w-4xl",
  "3xl": "sm:max-w-5xl",
} as const;

type OverlaySize = keyof typeof SHEET_WIDTH;

type OverlaySurfaceProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
  as?: "dialog" | "sheet";
  size?: OverlaySize;
  appearance: "form" | "detail" | "confirmation";
  danger?: boolean;
  busy?: boolean;
  hasDescription?: boolean;
  className?: string;
};

function OverlaySurface({
  open, onOpenChange, children, as = "dialog", size = "md", appearance,
  danger, busy, hasDescription, className,
}: OverlaySurfaceProps) {
  const opener = useRef<HTMLElement | null>(null);
  const changeOpen = (next: boolean) => {
    if (!busy || next) onOpenChange(next);
  };
  const props = {
    showCloseButton: false,
    "data-app-overlay": appearance,
    "data-overlay-tone": danger ? "danger" : undefined,
    ...(hasDescription ? {} : { "aria-describedby": undefined }),
    onOpenAutoFocus(event: Event) {
      const active = document.activeElement;
      const content = event.target;
      if (!(content instanceof HTMLElement)) return;
      opener.current = active instanceof HTMLElement && !content.contains(active) ? active : null;
      if (content.contains(active)) return;
      const firstField = '[data-overlay-fields] :is(input:not([type="hidden"], [type="checkbox"], [type="radio"]), textarea, select):not(:disabled)';
      const focusTarget = danger
        ? content.querySelector<HTMLElement>("[data-overlay-cancel]")
        : appearance === "form" && window.matchMedia("(pointer: fine)").matches
          ? Array.from(content.querySelectorAll<HTMLElement>(firstField)).find((field) => field.getClientRects().length)
          : undefined;
      if (focusTarget) {
        event.preventDefault();
        focusTarget.focus();
      }
    },
    onCloseAutoFocus(event: Event) {
      if (!opener.current?.isConnected || opener.current === document.body) return;
      event.preventDefault();
      opener.current.focus({ preventScroll: true });
    },
    onPointerDownOutside(event: Event) {
      if (busy || danger || appearance === "form") event.preventDefault();
    },
  };

  return as === "sheet" ? (
    <Sheet open={open} onOpenChange={changeOpen}>
      <SheetContent {...props} className={cn("flex min-w-0 flex-col overflow-hidden bg-card p-0", SHEET_WIDTH[size], className)}>
        {children}
      </SheetContent>
    </Sheet>
  ) : (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent {...props} className={cn("flex w-full flex-col gap-0 overflow-hidden bg-card p-0", DIALOG_WIDTH[size], className)}>
        {children}
      </DialogContent>
    </Dialog>
  );
}

type OverlayHeading = {
  title: ReactNode;
  description?: ReactNode;
  icon?: ReactNode;
  headerActions?: ReactNode;
  showCloseButton?: boolean;
};

function OverlayFrame({
  title, description, icon, headerActions, showCloseButton = true, body, footer, sheet,
}: OverlayHeading & { body?: ReactNode; footer?: ReactNode; sheet?: boolean }) {
  const Title = sheet ? SheetTitle : DialogTitle;
  const Description = sheet ? SheetDescription : DialogDescription;
  const Close = sheet ? SheetClose : DialogClose;

  return (
    <>
      <header data-overlay-header>
        {icon && typeof icon !== "string" ? <span data-overlay-icon aria-hidden>{icon}</span> : null}
        <div className="min-w-0 flex-1">
          <Title>{title}</Title>
          {description ? <Description asChild><div data-overlay-description>{description}</div></Description> : null}
        </div>
        {headerActions || showCloseButton ? (
          <div className="flex shrink-0 items-center gap-1">
            {headerActions}
            {showCloseButton ? (
              <Close asChild>
                <button type="button" data-overlay-close aria-label="Close"><X className="size-4" aria-hidden /></button>
              </Close>
            ) : null}
          </div>
        ) : null}
      </header>
      {body ? <div data-overlay-body>{body}</div> : null}
      {footer ? <footer data-overlay-footer>{footer}</footer> : null}
    </>
  );
}

type OverlayFormProps = OverlayHeading & {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children?: ReactNode;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  submitLabel?: ReactNode;
  cancelLabel?: string;
  isSubmitting?: boolean;
  submitDisabled?: boolean;
  error?: ReactNode;
  secondaryAction?: ReactNode;
  size?: OverlaySize;
  as?: "dialog" | "sheet";
  footerNote?: ReactNode;
  contentClassName?: string;
  hideFooter?: boolean;
  showCancelButton?: boolean;
  tone?: "primary" | "danger";
};

export function AppFormDialog({
  open, onOpenChange, children, onSubmit, submitLabel = "Save", cancelLabel = "Cancel",
  isSubmitting, submitDisabled, error, secondaryAction, size = "md", as = "dialog", footerNote,
  contentClassName, hideFooter, showCancelButton = true, showCloseButton, tone = "primary",
  icon, ...heading
}: OverlayFormProps) {
  const compact = size === "sm" && as === "dialog";
  const danger = tone === "danger";
  const hasFields = children !== undefined && children !== null && children !== false;
  const footer = hideFooter ? undefined : (
    <>
      {footerNote ? <div data-overlay-footer-note>{footerNote}</div> : null}
      <div data-overlay-actions>
        {showCancelButton ? (
          <AppDialogActionButton data-overlay-cancel variant="secondary" disabled={isSubmitting} onClick={() => onOpenChange(false)}>
            {cancelLabel}
          </AppDialogActionButton>
        ) : null}
        {secondaryAction}
        <AppDialogActionButton type="submit" variant={danger ? "danger" : "primary"} loading={isSubmitting} disabled={submitDisabled}>
          {submitLabel}
        </AppDialogActionButton>
      </div>
    </>
  );

  return (
    <OverlaySurface
      open={open}
      onOpenChange={onOpenChange}
      as={as}
      size={size}
      appearance={compact ? "confirmation" : hideFooter ? "detail" : "form"}
      danger={danger}
      busy={isSubmitting}
      hasDescription={Boolean(heading.description)}
    >
      <form
        data-overlay-form
        aria-busy={isSubmitting || undefined}
        onSubmit={(event) => {
          event.preventDefault();
          event.stopPropagation();
          if (!isSubmitting && !submitDisabled) onSubmit(event);
        }}
      >
        <OverlayFrame
          {...heading}
          sheet={as === "sheet"}
          icon={icon && typeof icon !== "string" ? icon : danger && <AlertTriangle className="size-5" />}
          showCloseButton={!isSubmitting && (showCloseButton ?? !compact)}
          body={hasFields || error ? (
            <fieldset disabled={isSubmitting} data-overlay-fields className={contentClassName}>
              {children}
              {error ? <p role="alert" data-overlay-error>{error}</p> : null}
            </fieldset>
          ) : undefined}
          footer={footer}
        />
      </form>
    </OverlaySurface>
  );
}

type ConfirmShellProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  confirmLabel: ReactNode;
  cancelLabel?: string;
  tone?: "primary" | "danger";
  busy?: boolean;
  showCancel?: boolean;
  extraAction?: ReactNode;
  confirmDisabled?: boolean;
  error?: ReactNode;
  onConfirm: () => void;
};

export function ConfirmShell({
  confirmLabel, busy, showCancel, extraAction, confirmDisabled, onConfirm, ...dialog
}: ConfirmShellProps) {
  return (
    <AppFormDialog
      {...dialog}
      size="sm"
      submitLabel={confirmLabel}
      isSubmitting={busy}
      showCancelButton={showCancel}
      secondaryAction={extraAction}
      submitDisabled={confirmDisabled}
      onSubmit={onConfirm}
    />
  );
}

type AppDialogSectionProps = {
  title?: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
  accent?: boolean;
  /** Lets the title toggle the body open and closed. */
  collapsible?: boolean;
  /** Initial state of a collapsible section (default open). */
  defaultOpen?: boolean;
};

/** A titled block inside a dialog or sheet. */
export function AppDialogSection({ title, description, children, actions, className, accent, collapsible, defaultOpen = true }: AppDialogSectionProps) {
  const [open, setOpen] = useState(defaultOpen);
  const expanded = !collapsible || open;
  return (
    <section className={cn("flex flex-col gap-3", accent && "rounded-xl border border-border bg-muted/55 p-4", className)}>
      {title || description || actions ? (
        <header className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            {title && collapsible ? (
              <h3 className="text-[.92rem] font-semibold text-foreground">
                <button
                  type="button"
                  onClick={() => setOpen((v) => !v)}
                  aria-expanded={open}
                  className="flex items-center gap-1.5 text-left"
                >
                  <ChevronDown className={cn("h-4 w-4 shrink-0 transition-transform", !open && "-rotate-90")} />
                  {title}
                </button>
              </h3>
            ) : title ? (
              <h3 className="text-[.92rem] font-semibold text-foreground">{title}</h3>
            ) : null}
            {description ? <p className="mt-0.5 text-xs text-muted-foreground">{description}</p> : null}
          </div>
          {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      {expanded ? <div className="text-sm text-foreground">{children}</div> : null}
    </section>
  );
}

type AppSheetProps = OverlayHeading & {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
  footer?: ReactNode;
  size?: OverlaySize;
  contentClassName?: string;
  padded?: boolean;
};

export function AppSheet({
  open, onOpenChange, children, footer, size = "lg", contentClassName, padded = true, ...heading
}: AppSheetProps) {
  return (
    <OverlaySurface
      open={open}
      onOpenChange={onOpenChange}
      as="sheet"
      appearance="detail"
      size={size}
      hasDescription={Boolean(heading.description)}
      className={contentClassName}
    >
      <OverlayFrame
        {...heading}
        sheet
        body={padded ? <div data-overlay-section>{children}</div> : children}
        footer={footer ? <div data-overlay-actions>{footer}</div> : undefined}
      />
    </OverlaySurface>
  );
}

type AppDetailDialogProps = Omit<AppSheetProps, "children" | "footer" | "padded"> & {
  sections: Array<{
    title?: ReactNode;
    description?: ReactNode;
    content: ReactNode;
    actions?: ReactNode;
    accent?: boolean;
  }>;
  actions?: ReactNode;
};

export function AppDetailDialog({ sections, actions, ...sheet }: AppDetailDialogProps) {
  return (
    <AppSheet {...sheet} padded={false} footer={actions}>
      <div className="divide-y divide-border">
        {sections.map(({ content, ...section }, index) => (
          <div key={index} data-overlay-section>
            <AppDialogSection {...section}>{content}</AppDialogSection>
          </div>
        ))}
      </div>
    </AppSheet>
  );
}

export { AppDialogActionButton };
