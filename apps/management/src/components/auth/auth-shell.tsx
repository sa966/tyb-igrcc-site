import Image from "next/image";
import type { ReactNode } from "react";

import { APP_ASSETS, APP_STRINGS } from "@/constants/app-strings";

import { AuthImageCarousel } from "./auth-image-carousel";

/** The one sign-in layout: course photos on the left (desktop), title and the form card on the right. */
export function AuthShell({
  title,
  subtitle,
  context = "TYB International",
  children,
  footer,
}: {
  title: string;
  subtitle?: ReactNode;
  /** Small line above the title saying which door this is. */
  context?: string;
  children?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="flex min-h-dvh bg-background">
      <div className="relative hidden lg:block lg:w-1/2">
        <AuthImageCarousel />
      </div>

      <main className="flex w-full items-center justify-center bg-muted/40 p-6 lg:w-1/2 lg:p-16">
        <div className="w-full max-w-[380px] space-y-6">
          <div className="flex flex-col items-center gap-1.5 text-center">
            <Image
              src={APP_ASSETS.logo}
              alt={`${APP_STRINGS.organizationShortName} logo`}
              width={48}
              height={48}
              className="mb-3 rounded-lg bg-white"
              priority
            />
            <p className="text-[11px] font-medium uppercase tracking-wider text-primary/70">{context}</p>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
            {subtitle ? <p className="text-sm text-muted-foreground">{subtitle}</p> : null}
          </div>
          <div className="rounded-lg border border-border/70 bg-card p-5 sm:p-6">{children}</div>
          {footer ? (
            <div className="flex flex-wrap justify-center gap-x-5 gap-y-2 text-xs text-muted-foreground">{footer}</div>
          ) : null}
        </div>
      </main>
    </div>
  );
}

/** Inline form error; the text has already been through getErrorMessage. */
export function AuthError({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-700 dark:text-red-300">
      {children}
    </p>
  );
}

/** A quiet text link for under the form or beside a field. */
export const AUTH_LINK = "text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline";
