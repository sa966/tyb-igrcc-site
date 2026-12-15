import { ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { cn } from "@/lib/utils";
import { Heading, Text } from "@/components/ui/typography";
import { DashboardSurface } from "./dashboard-surface";

type StatCardProps = {
  title: string;
  value: string;
  subtitle?: string;
  trend?: {
    value: string;
    isPositive?: boolean;
    label?: string;
  };
  icon?: ReactNode;
  className?: string;
};

export function StatCard({ title, value, subtitle, trend, icon, className }: StatCardProps) {
  return (
    <DashboardSurface
      className={cn("gap-3", className)}
      padding="md"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Text variant="eyebrow">{title}</Text>
          <Heading size="xs" weight="medium" className="mt-1.5">
            {value}
          </Heading>
        </div>
        {icon ? (
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border bg-muted text-primary">
            {icon}
          </div>
        ) : null}
      </div>

      <div className="flex items-center gap-2">
        {trend ? (
          <span
            className={cn(
              "inline-flex items-center gap-0.5 text-xs font-medium",
              trend.isPositive ? "text-emerald-600" : "text-rose-600",
            )}
          >
            {trend.isPositive ? (
              <ArrowUpRight className="h-3.5 w-3.5" />
            ) : (
              <ArrowDownRight className="h-3.5 w-3.5" />
            )}
            {trend.value}
          </span>
        ) : null}
        {subtitle ? (
          <Text as="span" size="xs" tone="muted" className="truncate">
            {subtitle}
          </Text>
        ) : null}
      </div>
    </DashboardSurface>
  );
}