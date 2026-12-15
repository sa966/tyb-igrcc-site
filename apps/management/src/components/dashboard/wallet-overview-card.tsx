import { Wallet } from "lucide-react";

import type { DashboardOverviewMetrics } from "@/api/agents/dashboard";
import { cn } from "@/lib/utils";
import { Heading, Text } from "@/components/ui/typography";

import { DashboardSurface } from "./dashboard-surface";

type WalletOverviewCardProps = {
  metrics: DashboardOverviewMetrics;
  currency?: string;
  className?: string;
};

const currencyFormatter = (currency: string) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: currency || "NGN",
    notation: "compact",
    maximumFractionDigits: 1,
  });

export function WalletOverviewCard({ metrics, currency = "NGN", className }: WalletOverviewCardProps) {
  const formatter = currencyFormatter(currency);
  const fundedWallets = metrics.fundedWallets ?? 0;

  return (
    <DashboardSurface className={cn("flex h-full flex-col gap-4", className)} padding="sm">
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1">
          <Text variant="eyebrow">Wallet Balance</Text>
          <Heading size="sm">{formatter.format(metrics.totalWalletBalance ?? 0)}</Heading>
          <Text size="xs" tone="subtle">
            Across {fundedWallets.toLocaleString()} funded wallet{fundedWallets === 1 ? "" : "s"}.
          </Text>
        </div>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
          <Wallet className="h-4 w-4" />
        </span>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <div className="rounded-md border border-border bg-background px-3 py-2">
          <Text size="xs" tone="subtle">
            Top-ups today
          </Text>
          <Text size="sm" className="mt-1 font-semibold text-foreground">
            {formatter.format(metrics.walletTopupsToday ?? 0)}
          </Text>
        </div>
        <div className="rounded-md border border-border bg-background px-3 py-2">
          <Text size="xs" tone="subtle">
            Top-ups this week
          </Text>
          <Text size="sm" className="mt-1 font-semibold text-foreground">
            {formatter.format(metrics.walletTopupsThisWeek ?? 0)}
          </Text>
        </div>
        <div className="rounded-md border border-border bg-background px-3 py-2">
          <Text size="xs" tone="subtle">
            Spent this week
          </Text>
          <Text size="sm" className="mt-1 font-semibold text-foreground">
            {formatter.format(metrics.walletSpendThisWeek ?? 0)}
          </Text>
        </div>
      </div>
    </DashboardSurface>
  );
}
