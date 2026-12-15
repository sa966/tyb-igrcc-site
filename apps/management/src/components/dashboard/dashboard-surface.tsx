import { forwardRef, type HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

type DashboardSurfaceProps = HTMLAttributes<HTMLDivElement> & {
  padding?: "none" | "sm" | "md" | "lg";
};

const paddingMap: Record<NonNullable<DashboardSurfaceProps["padding"]>, string> = {
  none: "p-0",
  sm: "p-4",
  md: "p-5",
  lg: "p-7",
};

export const DashboardSurface = forwardRef<HTMLDivElement, DashboardSurfaceProps>(
  ({ className, children, padding = "md", ...props }, ref) => {
    return (
      <div
        ref={ref}
        data-slot="dashboard-surface"
        className={cn(
          "rounded-lg border border-border bg-card",
          paddingMap[padding],
          className,
        )}
        {...props}
      >
        {children}
      </div>
    );
  },
);

DashboardSurface.displayName = "DashboardSurface";