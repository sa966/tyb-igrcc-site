import type { ReactNode } from "react";

export function DetailHeader({ back, title, identity, subtitle, actions, children }: {
  back?: ReactNode;
  title: ReactNode;
  identity?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="space-y-3">
      {back ? <nav aria-label="Back to list" className="text-sm text-muted-foreground">{back}</nav> : null}
      <header className="overflow-hidden rounded-xl border border-border bg-card">
        <div className="flex flex-wrap items-start justify-between gap-4 px-5 py-5 sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            {identity}
            <div className="min-w-0 space-y-1">
              <h1 className="break-words text-2xl font-semibold leading-tight tracking-tight text-foreground sm:text-[1.75rem]">
                {title}
              </h1>
              {subtitle ? <div className="text-sm text-muted-foreground">{subtitle}</div> : null}
            </div>
          </div>
          {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
        </div>
        {children ? <div className="border-t border-border bg-muted/25">{children}</div> : null}
      </header>
    </div>
  );
}
