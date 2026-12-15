"use client";

import { useState, type ReactNode } from "react";
import { ChevronDown, Download, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { MENU_BUTTON, StatusDot } from "@/components/ops/page-kit";
import { EmptyState } from "@/components/ops/panel";
import { AppDropdown, AppDropdownCheckboxItem, AppDropdownContent, AppDropdownItem, AppDropdownTrigger } from "@/components/ui/app-dropdown";
import { AppTablePagination } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatCurrencySafe } from "@/lib/currency";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

export const PAGE = 50;
export const money = (value: unknown) => {
  const amount = Number(value ?? 0);
  return formatCurrencySafe(Object.is(amount, -0) ? 0 : amount, "NGN", { locale: "en-NG" });
};
export const count = (value: unknown) => Number(value ?? 0).toLocaleString("en-NG");
const reportTime = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Lagos", dateStyle: "medium", timeStyle: "short" });
export function when(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : reportTime.format(date);
}
export const sum = (values: Array<number | null | undefined>) => values.reduce<number>((n, v) => n + Number(v ?? 0), 0);

export async function saveBlob(load: () => Promise<Blob>, name: string) {
  try {
    const url = URL.createObjectURL(await load());
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    toast.error(getErrorMessage(e, "Couldn't download the report"));
  }
}

type Cell = ReactNode;
export type Row = Cell[];

/** A table with money columns as ₦ (right-aligned), an optional total row kept
 *  under every page, and pagination when it runs past one page. */
export function ReportTable({
  header,
  rows,
  moneyCols = [],
  numberCols = [],
  total,
  pageSize = PAGE,
  pagination,
}: {
  header: string[];
  rows: Row[];
  moneyCols?: number[];
  numberCols?: number[];
  total?: Row;
  pageSize?: number;
  pagination?: { page: number; setPage: (page: number) => void };
}) {
  const [localPage, setLocalPage] = useState(1);
  const { page, setPage } = pagination ?? { page: localPage, setPage: setLocalPage };
  if (!rows.length) return <EmptyState label="Nothing in this period." />;
  const right = (i: number) => moneyCols.includes(i) || numberCols.includes(i);
  const currentPage = Math.min(page, Math.ceil(rows.length / pageSize));
  const shown = rows.slice((currentPage - 1) * pageSize, currentPage * pageSize);
  const cell = (value: Cell, i: number) =>
    value === null || value === undefined || value === ""
      ? moneyCols.includes(i) ? "—" : ""
      : moneyCols.includes(i)
        ? money(value)
        : numberCols.includes(i) && typeof value === "number"
          ? count(value)
          : value;
  const renderRow = (row: Row, key: string | number, strong?: boolean) => {
    return (
      <TableRow key={key} className={strong ? "font-semibold" : undefined}>
        {row.map((value, i) => (
          <TableCell key={i} className={cn("tabular-nums", right(i) && "text-right")}>
            {cell(value, i)}
          </TableCell>
        ))}
      </TableRow>
    );
  };
  return (
    <div className="flex flex-col gap-2">
      <div className="min-w-0 overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring" tabIndex={0} role="region" aria-label={header.join(", ")}>
        <Table>
          <TableHeader>
            <TableRow>
              {header.map((h, i) => (
                <TableHead scope="col" key={h} className={cn("whitespace-nowrap", right(i) && "text-right")}>
                  {h}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((row, r) => renderRow(row, r))}
          </TableBody>
          {total ? <TableFooter>{renderRow(total, "total", true)}</TableFooter> : null}
        </Table>
      </div>
      {rows.length > pageSize ? (
        <AppTablePagination page={currentPage} pageSize={pageSize} total={rows.length} onPageChange={setPage} label="Rows" />
      ) : null}
    </div>
  );
}

/** Multi-choice filter in the same compact style as FilterMenu. */
export function MultiFilter({ label, options, selected, onChange }: { label: string; options: Array<{ value: string; label: string }>; selected: string[]; onChange: (next: string[]) => void }) {
  const current = !selected.length ? "All" : selected.length === 1 ? options.find((o) => o.value === selected[0])?.label ?? "1 selected" : `${selected.length} selected`;
  return (
    <AppDropdown>
      <AppDropdownTrigger asChild>
        <button type="button" className={cn(MENU_BUTTON, selected.length && "border-foreground/30 bg-muted")}>
          <span className="text-muted-foreground">{label}:</span>
          <span className={cn("text-foreground", selected.length && "font-medium")}>{current}</span>
          <ChevronDown className="size-3.5 text-muted-foreground" />
        </button>
      </AppDropdownTrigger>
      <AppDropdownContent align="start" className="max-h-80 w-60 overflow-y-auto">
        {options.map((o) => (
          <AppDropdownCheckboxItem
            key={o.value}
            checked={selected.includes(o.value)}
            onSelect={(e) => e.preventDefault()}
            onCheckedChange={(on) => onChange(on ? [...selected, o.value] : selected.filter((v) => v !== o.value))}
          >
            {o.label}
          </AppDropdownCheckboxItem>
        ))}
        {selected.length ? (
          <AppDropdownItem onSelect={() => onChange([])} className="text-muted-foreground">
            Clear
          </AppDropdownItem>
        ) : null}
      </AppDropdownContent>
    </AppDropdown>
  );
}

export function DownloadMenu({ onDownload, disabled }: { onDownload: (kind: "xlsx" | "pdf") => Promise<void>; disabled?: boolean }) {
  const [busy, setBusy] = useState(false);
  const run = (kind: "xlsx" | "pdf") => {
    setBusy(true);
    void onDownload(kind).finally(() => setBusy(false));
  };
  return (
    <AppDropdown>
      <AppDropdownTrigger asChild>
        <Button variant="outline" size="sm" disabled={busy || disabled}>
          {busy ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
          Export
        </Button>
      </AppDropdownTrigger>
      <AppDropdownContent align="end">
        <AppDropdownItem onSelect={() => run("xlsx")}>Excel</AppDropdownItem>
        <AppDropdownItem onSelect={() => run("pdf")}>PDF</AppDropdownItem>
      </AppDropdownContent>
    </AppDropdown>
  );
}

export function ReportError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card p-4 text-sm">
      <p>{message}</p>
      {onRetry ? <Button variant="outline" size="sm" onClick={onRetry}>Try again</Button> : null}
    </div>
  );
}

export function ReportStatus({ status }: { status: string }) {
  const key = status.trim().toLowerCase().replaceAll("_", " ");
  if (["success", "completed", "successful", "paid"].includes(key)) return <StatusDot tone="good">Paid</StatusDot>;
  if (["pending", "processing", "refund pending"].includes(key)) return <StatusDot tone="warn">{status}</StatusDot>;
  if (["failed", "reversed"].includes(key)) return <StatusDot tone="bad">{status}</StatusDot>;
  if (["refunded", "partially refunded"].includes(key)) return <StatusDot tone="info">{status}</StatusDot>;
  return <StatusDot tone="muted">{status || "Unknown"}</StatusDot>;
}
