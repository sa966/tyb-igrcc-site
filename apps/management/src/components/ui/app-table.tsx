"use client";

import * as React from "react";
import { downloadPdf } from "@/lib/export-pdf";
import type { ColumnDef, SortingState } from "@tanstack/react-table";
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronsUpDown, Download, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

import { SearchBox } from "@/components/ops/page-kit";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "./table";

/** Columns can opt into right alignment (e.g. money) via `meta: { align: "right" }`. */
function columnAlign<TData>(def: ColumnDef<TData, unknown>): "right" | undefined {
  const meta = def.meta as { align?: "right" } | undefined;
  return meta?.align;
}

type SearchConfig = {
  value: string;
  onChange: (next: string) => void;
  placeholder?: string;
  inputProps?: React.InputHTMLAttributes<HTMLInputElement>;
  label?: string;
};

/** Row checkboxes plus a bar of bulk actions for the selected rows. */
type SelectionConfig<TData> = {
  getRowId: (row: TData) => string;
  /** Bulk actions for the selected rows; call `clear` once done. */
  actions?: (rows: TData[], clear: () => void) => React.ReactNode;
  /** Rows that can't be selected (e.g. your own account). */
  isRowSelectable?: (row: TData) => boolean;
  /** File name for "Export selected"; every table gets the export. */
  exportName?: string;
  /** The CSV row for a record; defaults to the columns' plain values. */
  exportRow?: (row: TData) => Record<string, unknown>;
};

type PaginationConfig = {
  page: number;
  pageSize: number;
  total: number;
  onPageChange?: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  pageSizeOptions?: number[];
  label?: string;
  showPageSizeControl?: boolean;
};

export type AppDataTableProps<TData> = {
  columns: ColumnDef<TData, unknown>[];
  data: TData[];
  className?: string;
  isLoading?: boolean;
  emptyState?: React.ReactNode | { title?: string; description?: string; action?: React.ReactNode };
  search?: SearchConfig;
  /** A search box that filters the rows already loaded (no server round trip). */
  localSearch?: boolean | { placeholder?: string };
  /** Title/subtitle used on the PDF export. */
  pdf?: { title?: string; subtitle?: string };
  filters?: React.ReactNode;
  actions?: React.ReactNode;
  toolbar?: React.ReactNode;
  pagination?: PaginationConfig;
  initialSorting?: SortingState;
  onSortingChange?: (sorting: SortingState) => void;
  header?: React.ReactNode;
  footer?: React.ReactNode;
  onRowClick?: (row: TData) => void;
  selection?: SelectionConfig<TData>;
  /** Kept for API compatibility; both variants render the same clean style. */
  variant?: "default" | "flat";
};

export function AppDataTable<TData>({
  columns,
  data: allData,
  className,
  isLoading,
  emptyState,
  search: serverSearch,
  localSearch,
  pdf,
  filters,
  actions,
  toolbar,
  pagination,
  initialSorting = [],
  onSortingChange,
  header,
  footer,
  onRowClick,
  selection,
}: AppDataTableProps<TData>) {
  const [localQuery, setLocalQuery] = React.useState("");
  const search: SearchConfig | undefined =
    serverSearch ??
    (localSearch
      ? {
          value: localQuery,
          onChange: setLocalQuery,
          placeholder: typeof localSearch === "object" ? localSearch.placeholder : undefined,
        }
      : undefined);
  const data = React.useMemo(() => {
    const q = !serverSearch && localSearch ? localQuery.trim().toLowerCase() : "";
    if (!q) return allData;
    return allData.filter((row) => rowSearchText(row, selection?.exportRow).includes(q));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [allData, localQuery, localSearch, serverSearch]);
  // Kept across pages, so a selection can span several pages.
  const [selected, setSelected] = React.useState<Map<string, TData>>(new Map());
  const clearSelection = React.useCallback(() => setSelected(new Map()), []);
  const selectableRows = selection
    ? data.filter((row) => selection.isRowSelectable?.(row) ?? true)
    : [];
  const pageAllSelected =
    selectableRows.length > 0 && selectableRows.every((row) => selected.has(selection!.getRowId(row)));
  const toggleRow = (row: TData, on: boolean) =>
    setSelected((prev) => {
      const next = new Map(prev);
      const id = selection!.getRowId(row);
      if (on) next.set(id, row);
      else next.delete(id);
      return next;
    });
  const togglePage = (on: boolean) =>
    setSelected((prev) => {
      const next = new Map(prev);
      for (const row of selectableRows) {
        if (on) next.set(selection!.getRowId(row), row);
        else next.delete(selection!.getRowId(row));
      }
      return next;
    });
  const [internalSorting, setInternalSorting] = React.useState<SortingState>(initialSorting);

  const sorting = onSortingChange ? initialSorting : internalSorting;

  React.useEffect(() => {
    if (!onSortingChange) {
      setInternalSorting((prev) => {
        const prevStr = JSON.stringify(prev);
        const nextStr = JSON.stringify(initialSorting);
        if (prevStr !== nextStr) {
          return initialSorting;
        }
        return prev;
      });
    }
  }, [initialSorting, onSortingChange]);

  const allColumns = React.useMemo<ColumnDef<TData, unknown>[]>(() => {
    if (!selection) return columns;
    const select: ColumnDef<TData, unknown> = {
      id: "__select",
      enableSorting: false,
      header: () => (
        <Checkbox
          aria-label="Select all on this page"
          checked={pageAllSelected}
          onCheckedChange={(on) => togglePage(on === true)}
        />
      ),
      cell: ({ row }) => {
        const selectable = selection.isRowSelectable?.(row.original) ?? true;
        return (
          <span onClick={(e) => e.stopPropagation()}>
            <Checkbox
              aria-label="Select row"
              disabled={!selectable}
              checked={selected.has(selection.getRowId(row.original))}
              onCheckedChange={(on) => toggleRow(row.original, on === true)}
            />
          </span>
        );
      },
    };
    return [select, ...columns];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [columns, selection, selected, pageAllSelected, data]);

  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data,
    columns: allColumns,
    state: {
      sorting,
    },
    onSortingChange: (updater) => {
      const nextSorting =
        typeof updater === "function" ? updater(sorting) : updater;
      if (onSortingChange) {
        onSortingChange(nextSorting);
      } else {
        setInternalSorting(nextSorting);
      }
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    manualPagination: true,
    manualSorting: Boolean(onSortingChange),
  });

  const renderEmptyState = () => {
    if (!emptyState) {
      return (
        <div className="flex flex-col items-center justify-center gap-1.5 rounded-lg border border-dashed px-6 py-16 text-center">
          <p className="text-sm font-medium text-foreground">
            No records available
          </p>
          <p data-slot="ops-table-default-hint" className="text-xs text-muted-foreground">
            Try a different search or filter.
          </p>
        </div>
      );
    }

    if (React.isValidElement(emptyState)) {
      return emptyState;
    }

    const { title, description, action } = emptyState as {
      title?: string;
      description?: string;
      action?: React.ReactNode;
    };

    return (
      <div className="flex flex-col items-center justify-center gap-1.5 rounded-lg border border-dashed px-6 py-16 text-center">
        {title ? (
          <p className="text-sm font-medium text-foreground">{title}</p>
        ) : (
          <p className="text-sm font-medium text-foreground">No results found</p>
        )}
        <p data-slot={description ? undefined : "ops-table-default-hint"} className="max-w-md text-xs text-muted-foreground">
          {description ??
            "Try adjusting your filters or search criteria to reveal data."}
        </p>
        {action ? <div className="mt-1">{action}</div> : null}
      </div>
    );
  };

  const content = (
    <div data-slot="ops-data-table-content" className="flex flex-col gap-4">
      {header ? <div>{header}</div> : null}
      {toolbar ? (
        <div>{toolbar}</div>
      ) : (
        <DefaultToolbar search={search} filters={filters} actions={actions} />
      )}

      {selection && selected.size > 0 ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-primary/20 bg-primary/5 px-3 py-2 text-sm">
          <span className="font-medium text-foreground">{selected.size} selected</span>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {selection.actions?.([...selected.values()], clearSelection)}
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                downloadCsv(selection.exportName ?? "export", [...selected.values()], selection.exportRow)
              }
            >
              <Download className="h-4 w-4" aria-hidden /> Export CSV
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                void downloadPdf(
                  selection.exportName ?? "export",
                  pdf?.title ?? selection.exportName ?? "Export",
                  exportRecords([...selected.values()], selection.exportRow),
                  pdf?.subtitle,
                )
              }
            >
              <Download className="h-4 w-4" aria-hidden /> Export PDF
            </Button>
            <Button variant="ghost" size="sm" onClick={clearSelection}>
              Clear
            </Button>
          </div>
        </div>
      ) : null}

      <div data-slot="ops-data-table-results" className="relative">
        {isLoading && data.length === 0 ? (
          <div className="flex items-center justify-center gap-2 rounded-lg border border-dashed px-6 py-16 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading…
          </div>
        ) : data.length === 0 ? (
          renderEmptyState()
        ) : (
          <div
            data-slot="ops-data-table-frame"
            className={cn(
              "overflow-hidden rounded-lg border border-border transition-opacity",
              isLoading && "opacity-60",
            )}
          >
            <Table>
              <TableHeader className="bg-muted/60">
                {table.getHeaderGroups().map((headerGroup) => (
                  <TableRow key={headerGroup.id}>
                    {headerGroup.headers.map((header) => {
                      const direction = header.column.getIsSorted();
                      const label = flexRender(header.column.columnDef.header, header.getContext());
                      return (
                        <TableHead
                          key={header.id}
                          aria-sort={direction === "asc" ? "ascending" : direction === "desc" ? "descending" : undefined}
                          className={cn(
                            "h-10 px-4 text-xs font-medium text-muted-foreground",
                            columnAlign(header.column.columnDef) === "right" && "text-right",
                          )}
                        >
                          {header.isPlaceholder ? null : header.column.getCanSort() ? (
                            <button
                              type="button"
                              className="inline-flex items-center gap-1 rounded-sm text-left hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                              onClick={header.column.getToggleSortingHandler()}
                            >
                              {label}
                              <SortIndicator direction={direction || ""} />
                            </button>
                          ) : label}
                        </TableHead>
                      );
                    })}
                  </TableRow>
                ))}
              </TableHeader>
              <TableBody>
                {table.getRowModel().rows.map((row) => (
                  <TableRow
                    key={row.id}
                    data-state={row.getIsSelected() ? "selected" : undefined}
                    className={cn(
                      "border-t border-border",
                      onRowClick &&
                        "cursor-pointer transition-colors hover:bg-muted/50 active:bg-muted active:duration-0 focus-visible:bg-muted focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring",
                    )}
                    onClick={() => onRowClick?.(row.original)}
                    tabIndex={onRowClick ? 0 : undefined}
                    onKeyDown={onRowClick ? (event) => {
                      if (event.target !== event.currentTarget || !["Enter", " "].includes(event.key)) return;
                      event.preventDefault();
                      onRowClick(row.original);
                    } : undefined}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <TableCell
                        key={cell.id}
                        className={cn(
                          "px-4 py-3 text-sm",
                          columnAlign(cell.column.columnDef) === "right" && "text-right",
                        )}
                      >
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>

      {pagination ? (
        <AppTablePagination {...pagination} isLoading={isLoading} />
      ) : null}

      {footer ? <div>{footer}</div> : null}
    </div>
  );

  return (
    <div data-slot="ops-data-table" className={cn("rounded-lg border border-border bg-card", className)}>
      <div data-slot="ops-data-table-body" className="flex flex-col gap-5 p-5">{content}</div>
    </div>
  );
}

type DefaultToolbarProps = {
  search?: SearchConfig;
  filters?: React.ReactNode;
  actions?: React.ReactNode;
};

function DefaultToolbar({ search, filters, actions }: DefaultToolbarProps) {
  if (!search && !filters && !actions) {
    return null;
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      {search ? (
        <SearchBox
          value={search.value}
          onChange={search.onChange}
          placeholder={search.placeholder ?? "Search"}
          className={search.inputProps?.className}
        />
      ) : null}
      {filters ? <div className="flex flex-wrap items-center gap-2">{filters}</div> : null}
      {actions ? <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

type PaginationProps = PaginationConfig & {
  className?: string;
};
export function AppTablePagination({
  page,
  pageSize,
  total,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 25, 50, 100],
  label = "Results",
  className,
  showPageSizeControl,
  isLoading,
}: PaginationProps & { isLoading?: boolean }) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  const start = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(total, page * pageSize);

  const mergedPageSizeOptions = React.useMemo(() => {
    const optionSet = new Set(pageSizeOptions);
    optionSet.add(pageSize);
    return Array.from(optionSet).sort((a, b) => a - b);
  }, [pageSizeOptions, pageSize]);

  const pageSizeValue = React.useMemo(() => String(pageSize), [pageSize]);

  const shouldRenderPageSizeSelect =
    Boolean(showPageSizeControl) && typeof onPageSizeChange === "function";

  const onPageSizeChangeRef = React.useRef(onPageSizeChange);
  const pageSizeRef = React.useRef(pageSize);

  React.useEffect(() => {
    onPageSizeChangeRef.current = onPageSizeChange;
    pageSizeRef.current = pageSize;
  }, [onPageSizeChange, pageSize]);

  const handlePageSizeChange = React.useCallback(
    (val: string) => {
      const numVal = Number(val);
      if (numVal !== pageSizeRef.current) {
        onPageSizeChangeRef.current?.(numVal);
      }
    },
    [],
  );

  const onPageChangeRef = React.useRef(onPageChange);
  React.useEffect(() => {
    onPageChangeRef.current = onPageChange;
  }, [onPageChange]);

  const handlePrevPage = React.useCallback(() => {
    if (page > 1 && onPageChangeRef.current) {
      onPageChangeRef.current(page - 1);
    }
  }, [page]);

  const handleNextPage = React.useCallback(() => {
    if (page < totalPages && onPageChangeRef.current) {
      onPageChangeRef.current(page + 1);
    }
  }, [page, totalPages]);

  return (
    <div
      className={cn(
        "flex flex-col gap-4 md:flex-row md:items-center md:justify-between",
        className,
      )}
    >
      <p className="text-sm text-muted-foreground">
        {total > 0
          ? `Showing ${start}-${end} of ${total} ${label.toLowerCase()}`
          : `No ${label.toLowerCase()} to display`}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        {shouldRenderPageSizeSelect && (
          <div className="flex items-center gap-2 text-sm">
            <span className="text-muted-foreground">Rows</span>
            <Select value={pageSizeValue} onValueChange={handlePageSizeChange}>
              <SelectTrigger className="h-9 w-24">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {mergedPageSizeOptions.map((option) => (
                  <SelectItem key={option} value={String(option)}>
                    {option}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handlePrevPage}
            disabled={isLoading || page <= 1}
          >
            Previous
          </Button>
          <span className="text-sm text-muted-foreground">
            Page {total > 0 ? page : 0}
            {total > 0 && ` of ${totalPages}`}
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={handleNextPage}
            disabled={isLoading || total === 0 || page >= totalPages}
          >
            Next
          </Button>
        </div>
      </div>
    </div>
  );
}

/** The selected rows as a CSV: `exportRow` when given, otherwise each
 *  record's own plain fields (nested objects are skipped). */
function exportRecords<TData>(rows: TData[], exportRow?: (row: TData) => Record<string, unknown>) {
  return rows.map((row) =>
    exportRow
      ? exportRow(row)
      : Object.fromEntries(
          Object.entries(row as Record<string, unknown>).filter(
            ([, v]) => v == null || ["string", "number", "boolean"].includes(typeof v),
          ),
        ),
  );
}

/** Lower-cased text of a row's visible values, for the table's own search. */
function rowSearchText<TData>(row: TData, exportRow?: (row: TData) => Record<string, unknown>): string {
  return Object.values(exportRecords([row], exportRow)[0] ?? {})
    .map((v) => (v == null ? "" : String(v)))
    .join(" ")
    .toLowerCase();
}

function downloadCsv<TData>(name: string, rows: TData[], exportRow?: (row: TData) => Record<string, unknown>) {
  const records = exportRecords(rows, exportRow);
  const headers = [...new Set(records.flatMap((r) => Object.keys(r)))];
  const cell = (v: unknown) => {
    const text = v == null ? "" : String(v);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const csv = [headers.map(cell).join(","), ...records.map((r) => headers.map((h) => cell(r[h])).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

function SortIndicator({ direction }: { direction: string | false }) {
  if (direction === "asc") {
    return <ArrowUp className="h-3 w-3 text-muted-foreground" />;
  }
  if (direction === "desc") {
    return <ArrowDown className="h-3 w-3 text-muted-foreground" />;
  }
  return <ChevronsUpDown className="h-3 w-3 text-muted-foreground/50" />;
}


export type { PaginationConfig, SearchConfig, SelectionConfig };
export { SortingState };