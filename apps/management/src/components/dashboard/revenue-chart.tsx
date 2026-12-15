import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { cn } from "@/lib/utils";
import { Heading, Text } from "@/components/ui/typography";
import { DashboardSurface } from "./dashboard-surface";

type PaymentChartDatum = {
  date: string;
  successful: number;
  paystack: number;
  manual: number;
  gross: number;
  pending: number;
};

type RevenueChartProps = {
  data: PaymentChartDatum[];
  /** This year, by source. Wallet spend is money already counted when the
   *  wallet was topped up, so it is shown but never added to revenue. */
  paystack: number;
  manual: number;
  currency?: string;
  className?: string;
};

const currencyFormatter = (currency: string) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    notation: "compact",
  });

export function RevenueChart({
  data,
  paystack,
  manual,
  currency = "USD",
  className,
}: RevenueChartProps) {
  const formatter = currencyFormatter(currency);

  return (
    <DashboardSurface
      className={cn("gap-6", className)}
      padding="sm"
    >
      <div className="space-y-2">
        <Text variant="eyebrow">Payment Performance · this year</Text>
        <Heading size="sm">{formatter.format(paystack + manual)}</Heading>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#16a34a]" aria-hidden />
            Paystack <strong className="font-semibold">{formatter.format(paystack)}</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#d97706]" aria-hidden />
            Manual <strong className="font-semibold">{formatter.format(manual)}</strong>
          </span>
        </div>
      </div>

      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <defs>
              <linearGradient id="revenueGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#16a34a" stopOpacity={0.35} />
                <stop offset="95%" stopColor="#16a34a" stopOpacity={0} />
              </linearGradient>
              <linearGradient id="manualGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#d97706" stopOpacity={0.35} />
                <stop offset="95%" stopColor="#d97706" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(210 17% 90% / 0.6)" />
            <XAxis
              dataKey="date"
              stroke="hsl(var(--muted-foreground))"
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
              tickMargin={8}
            />
            <YAxis
              stroke="hsl(var(--muted-foreground))"
              tickFormatter={(value) => formatter.format(value)}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--card)",
                borderRadius: "12px",
                border: "1px solid var(--border)",
                boxShadow: "0 10px 40px -12px rgba(15, 118, 110, 0.35)",
              }}
              labelStyle={{ fontSize: 12, fontWeight: 600, color: "hsl(var(--foreground))" }}
              itemStyle={{ fontSize: 11, color: "hsl(var(--muted-foreground))" }}
              formatter={(value) => formatter.format(Number(value))}
            />
            <Area
              type="monotone"
              dataKey="paystack"
              name="Paystack"
              stackId="money"
              stroke="hsl(145, 71%, 35%)"
              strokeWidth={2.5}
              fill="url(#revenueGradient)"
              dot={{ r: 3 }}
              activeDot={{ r: 5 }}
            />
            <Area
              type="monotone"
              dataKey="manual"
              name="Manual"
              stackId="money"
              stroke="#d97706"
              strokeWidth={2}
              fill="url(#manualGradient)"
              dot={{ r: 2 }}
              activeDot={{ r: 4 }}
            />
            <Legend wrapperStyle={{ fontSize: 11, paddingTop: 12 }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </DashboardSurface>
  );
}

