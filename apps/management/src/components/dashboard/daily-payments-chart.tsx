import { useEffect, useId, useMemo, useRef, useState } from "react"
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type RectangleProps,
} from "recharts"
import { format, parseISO } from "date-fns"

import type { DashboardPaymentSummary } from "@/api/agents/dashboard"
import { cn } from "@/lib/utils"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Heading, Text } from "@/components/ui/typography"

import { DashboardSurface } from "./dashboard-surface"

type DailyPaymentsChartProps = {
  payments: DashboardPaymentSummary[]
  currency?: string
  className?: string
}

type ChartDatum = {
  category: string
  value: number
  accent: string
  suffix?: string
}

const statusPalette: Record<string, string> = {
  Successful: "#166534",
  Pending: "#c08401",
  Failed: "#b91c1c",
  Refunded: "#0f766e",
}

const numberFormatter = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
})

const clamp = (value: number) => Math.min(255, Math.max(0, value))

const toHex = (value: number) => value.toString(16).padStart(2, "0")

const parseHex = (hex: string) => {
  let sanitized = hex.trim()
  if (sanitized.startsWith("#")) {
    sanitized = sanitized.slice(1)
  }
  if (sanitized.length === 3) {
    sanitized = sanitized
      .split("")
      .map((char) => char + char)
      .join("")
  }
  if (sanitized.length !== 6) {
    return null
  }

  const r = parseInt(sanitized.slice(0, 2), 16)
  const g = parseInt(sanitized.slice(2, 4), 16)
  const b = parseInt(sanitized.slice(4, 6), 16)

  if ([r, g, b].some((component) => Number.isNaN(component))) {
    return null
  }

  return { r, g, b }
}

const lightenColor = (hex: string, amount = 0.2) => {
  const parsed = parseHex(hex)
  if (!parsed) return hex
  const { r, g, b } = parsed
  const next = {
    r: clamp(Math.round(r + (255 - r) * amount)),
    g: clamp(Math.round(g + (255 - g) * amount)),
    b: clamp(Math.round(b + (255 - b) * amount)),
  }
  return `#${toHex(next.r)}${toHex(next.g)}${toHex(next.b)}`
}

const darkenColor = (hex: string, amount = 0.2) => {
  const parsed = parseHex(hex)
  if (!parsed) return hex
  const { r, g, b } = parsed
  const next = {
    r: clamp(Math.round(r * (1 - amount))),
    g: clamp(Math.round(g * (1 - amount))),
    b: clamp(Math.round(b * (1 - amount))),
  }
  return `#${toHex(next.r)}${toHex(next.g)}${toHex(next.b)}`
}

const createCurrencyFormatter = (currency: string) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  })

const safeFormatDate = (value: string) => {
  try {
    return format(parseISO(value), "MMM d, yyyy")
  } catch {
    return value
  }
}

const sortDatesDescending = (dates: string[]) =>
  dates
    .slice()
    .sort((a, b) => {
      const first = new Date(a).getTime()
      const second = new Date(b).getTime()
      return Number.isNaN(second) || Number.isNaN(first) ? 0 : second - first
    })

export function DailyPaymentsChart({ payments, currency = "USD", className }: DailyPaymentsChartProps) {
  const formatter = useMemo(() => createCurrencyFormatter(currency), [currency])
  const previousValuesRef = useRef<Record<string, number>>({})
  const hasInitialisedRef = useRef(false)
  const [glowingCategories, setGlowingCategories] = useState<Record<string, number>>({})

  const options = useMemo(() => {
    const distinct = new Map<string, string>()
    payments.forEach((payment) => {
      if (!payment.paymentDate) return
      distinct.set(payment.paymentDate, safeFormatDate(payment.paymentDate))
    })
    return sortDatesDescending(Array.from(distinct.keys())).map((value) => ({
      value,
      label: distinct.get(value) ?? value,
    }))
  }, [payments])

  const [selectedDate, setSelectedDate] = useState<string | undefined>(() => options[0]?.value)

  useEffect(() => {
    previousValuesRef.current = {}
    hasInitialisedRef.current = false
  }, [selectedDate])

  useEffect(() => {
    if (options.length === 0) {
      setSelectedDate(undefined)
      return
    }
    if (!selectedDate || !options.find((option) => option.value === selectedDate)) {
      setSelectedDate(options[0]?.value)
    }
  }, [options, selectedDate])

  const selectedPayment = useMemo(() => {
    if (!selectedDate) return undefined
    return payments.find((payment) => payment.paymentDate === selectedDate)
  }, [payments, selectedDate])

  const chartData: ChartDatum[] = useMemo(() => {
    if (!selectedPayment) {
      return []
    }

    return [
      {
        category: "Successful",
        value: selectedPayment.successfulPayments ?? 0,
        accent: statusPalette.Successful,
        suffix: `${formatter.format(selectedPayment.totalSuccessAmount ?? 0)} success volume`,
      },
      {
        category: "Pending",
        value: selectedPayment.pendingPayments ?? 0,
        accent: statusPalette.Pending,
      },
      {
        category: "Failed",
        value: selectedPayment.failedPayments ?? 0,
        accent: statusPalette.Failed,
      },
      {
        category: "Refunded",
        value: selectedPayment.refundedPayments ?? 0,
        accent: statusPalette.Refunded,
      },
    ]
  }, [formatter, selectedPayment])

  useEffect(() => {
    if (!selectedPayment) {
      previousValuesRef.current = {}
      hasInitialisedRef.current = false
      return
    }

    const nextValues: Record<string, number> = {
      Successful: selectedPayment.successfulPayments ?? 0,
      Pending: selectedPayment.pendingPayments ?? 0,
      Failed: selectedPayment.failedPayments ?? 0,
      Refunded: selectedPayment.refundedPayments ?? 0,
    }

    if (!hasInitialisedRef.current) {
      previousValuesRef.current = nextValues
      hasInitialisedRef.current = true
      return
    }

    const previousValues = previousValuesRef.current
    const categoriesWithIncrease = Object.entries(nextValues)
      .filter(([category, value]) => value > (previousValues[category] ?? 0))
      .map(([category]) => category)

    previousValuesRef.current = nextValues

    if (categoriesWithIncrease.length) {
      const timestamp = Date.now()
      setGlowingCategories((current) => {
        const next = { ...current }
        categoriesWithIncrease.forEach((category) => {
          next[category] = timestamp
        })
        return next
      })
    }
  }, [selectedPayment])

  useEffect(() => {
    const entries = Object.entries(glowingCategories)
    if (!entries.length) return

    const timers = entries.map(([category, timestamp]) =>
      window.setTimeout(() => {
        setGlowingCategories((current) => {
          if (current[category] !== timestamp) {
            return current
          }
          // eslint-disable-next-line @typescript-eslint/no-unused-vars
          const { [category]: _removed, ...rest } = current
          return rest
        })
      }, 2400),
    )

    return () => {
      timers.forEach((timer) => window.clearTimeout(timer))
    }
  }, [glowingCategories])

  const highlightCategories = useMemo(() => new Set(Object.keys(glowingCategories)), [glowingCategories])

  const headingDate = options.find((option) => option.value === selectedDate)?.label

  return (
    <DashboardSurface className={cn("flex flex-col gap-5", className)} padding="sm">
      <div className="flex flex-col gap-4">
        <div>
          <Text variant="eyebrow">Daily Payments</Text>
          <Heading size="xs" className="mt-1">
            {headingDate ?? "No date selected"}
          </Heading>
        </div>

        <div className="flex items-center justify-between gap-3">
          <div className="space-y-1">
            <Text size="sm" tone="brand" weight="medium">
              {numberFormatter.format(selectedPayment?.totalPayments ?? 0)} total payments
            </Text>
            <Text size="xs" tone="subtle">
              Gross volume{" "}
              <Text as="span" tone="accent" weight="semibold">
                {formatter.format(selectedPayment?.grossAmount ?? 0)}
              </Text>
            </Text>
          </div>

          <Select value={selectedDate} onValueChange={setSelectedDate}>
            <SelectTrigger className="h-9 w-48 rounded-md border border-primary/25 bg-card text-xs font-medium text-primary">
              <SelectValue placeholder="Select date" />
            </SelectTrigger>
            <SelectContent className="rounded-md border border-border bg-card text-sm text-foreground shadow-md">
              {options.map((option) => (
                <SelectItem
                  key={option.value}
                  value={option.value}
                  className="text-xs font-medium text-foreground focus:bg-muted focus:text-foreground"
                >
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="h-60">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} barCategoryGap={24}>
            <defs>
              <filter id="dailyPaymentsGlow" x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation="6" result="coloredBlur" />
                <feMerge>
                  <feMergeNode in="coloredBlur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(210 17% 90% / 0.6)" vertical={false} />
            <XAxis
              dataKey="category"
              tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
              tickFormatter={(value) => numberFormatter.format(value)}
              axisLine={false}
              tickLine={false}
              allowDecimals={false}
            />
            <Tooltip
              cursor={{ fill: "rgba(236, 245, 233, 0.55)" }}
              contentStyle={{
                backgroundColor: "var(--card)",
                borderRadius: "12px",
                border: "1px solid var(--border)",
                boxShadow: "0 10px 40px -12px rgba(15, 118, 110, 0.35)",
              }}
              labelStyle={{ fontSize: 12, fontWeight: 600, color: "hsl(var(--foreground))" }}
              itemStyle={{ fontSize: 11, color: "hsl(var(--muted-foreground))" }}
              formatter={(value, name, tooltipPayload) => {
                const numValue = typeof value === "number" ? value : 0
                const payloadRecord =
                  tooltipPayload && typeof tooltipPayload === "object" && "payload" in tooltipPayload
                    ? (tooltipPayload.payload as ChartDatum)
                    : undefined
                const suffix = payloadRecord?.suffix ? ` · ${payloadRecord.suffix}` : ""
                return [`${numberFormatter.format(numValue)} payments${suffix}`, name as string]
              }}
            />
            <Bar
              dataKey="value"
              label={{
                position: "top",
                formatter: (value) =>
                  typeof value === "number" && value > 0 ? numberFormatter.format(value) : value ?? "",
                fill: "hsl(var(--muted-foreground))",
                fontSize: 11,
              }}
              shape={(shapeProps: unknown) => {
                const props = shapeProps as RectangleProps & { payload?: ChartDatum }
                const { payload, x, y, width, height } = props
                return (
                  <RealtimeBar
                    x={x ?? 0}
                    y={y ?? 0}
                    width={width ?? 0}
                    height={height ?? 0}
                    accent={payload?.accent ?? statusPalette.Successful}
                    highlight={highlightCategories.has(payload?.category ?? "")}
                  />
                )
              }}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </DashboardSurface>
  )
}

type RealtimeBarProps = Pick<RectangleProps, "x" | "y" | "width" | "height"> & {
  accent: string
  highlight: boolean
}

function RealtimeBar({ x = 0, y = 0, width = 0, height = 0, accent, highlight }: RealtimeBarProps) {
  const gradientId = useId()
  const sheenId = useId()
  const glossId = useId()

  if (width <= 0 || height <= 0) return null

  const radius = 14
  const glowTop = Math.min(20, height * 0.35)

  const baseLight = lightenColor(accent, 0.45)
  const midTone = lightenColor(accent, 0.18)
  const deepTone = darkenColor(accent, 0.32)
  const glossTone = lightenColor(accent, 0.6)
  const haloTone = lightenColor(accent, 0.55)
  // const shadowTone = darkenColor(accent, 0.6)

  return (
    <g>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stopColor={deepTone} />
          <stop offset="60%" stopColor={midTone} />
          <stop offset="100%" stopColor={baseLight} />
        </linearGradient>
        <linearGradient id={sheenId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgba(255,255,255,0.7)" />
          <stop offset="40%" stopColor="rgba(255,255,255,0.35)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0)" />
        </linearGradient>
        <linearGradient id={glossId} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="rgba(255,255,255,0)" />
          <stop offset="45%" stopColor="rgba(255,255,255,0.4)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0)" />
        </linearGradient>
      </defs>

      <rect x={x} y={y} width={width} height={height} fill={`url(#${gradientId})`} rx={radius} ry={radius} />
      <rect x={x} y={y} width={width} height={glowTop} fill="#ffffff" opacity={0.2} rx={radius} ry={radius} />
      <rect
        x={x + width * 0.08}
        y={y + height * 0.08}
        width={width * 0.84}
        height={Math.max(height * 0.42, 18)}
        fill={`url(#${sheenId})`}
        style={{ mixBlendMode: "screen" }}
        rx={radius}
        ry={radius}
        className="animate-pulse"
      />
      <rect
        x={x}
        y={y}
        width={width}
        height={Math.max(height * 0.16, 12)}
        fill={glossTone}
        opacity={0.22}
        rx={radius}
        ry={radius}
      />
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        fill={`url(#${glossId})`}
        opacity={0.18}
        rx={radius}
        ry={radius}
      />
      {highlight ? (
        <g transform={`translate(${x + width / 2}, ${y})`}>
          <circle r={18} fill={accent} opacity={0.12} className="animate-ping" />
          <circle r={13} fill={haloTone} opacity={0.25} />
          <circle r={9} fill="none" stroke={haloTone} strokeWidth={1.5} className="animate-pulse" opacity={0.65} />
          <circle
            r={7}
            fill={haloTone}
            className="animate-pulse"
            style={{ filter: "url(#dailyPaymentsGlow)" }}
          />
        </g>
      ) : null}
    </g>
  )
}



