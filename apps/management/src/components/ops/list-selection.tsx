"use client";

import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";

/** Checkbox selection for a plain list (pages that don't use AppDataTable). */
export function useListSelection<T>(rows: T[], getId: (row: T) => string, canSelect: (row: T) => boolean = () => true) {
  const [ids, setIds] = useState<Set<string>>(new Set());
  const selectable = rows.filter(canSelect);
  const selected = selectable.filter((row) => ids.has(getId(row)));
  return {
    selected,
    isSelected: (row: T) => ids.has(getId(row)),
    canSelect,
    toggle: (row: T, on: boolean) =>
      setIds((prev) => {
        const next = new Set(prev);
        if (on) next.add(getId(row));
        else next.delete(getId(row));
        return next;
      }),
    allSelected: selectable.length > 0 && selected.length === selectable.length,
    toggleAll: (on: boolean) => setIds(on ? new Set(selectable.map(getId)) : new Set()),
    clear: () => setIds(new Set()),
  };
}

/** "Select all" plus the bulk actions for the selected rows. */
export function SelectionBar({
  count,
  total,
  allSelected,
  onToggleAll,
  onClear,
  children,
}: {
  count: number;
  total: number;
  allSelected: boolean;
  onToggleAll: (on: boolean) => void;
  onClear: () => void;
  children?: ReactNode;
}) {
  if (total === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2 text-sm">
      <Checkbox aria-label="Select all" checked={allSelected} onCheckedChange={(on) => onToggleAll(on === true)} />
      <span className="text-muted-foreground">{count > 0 ? `${count} selected` : "Select all"}</span>
      {count > 0 ? (
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {children}
          <Button variant="ghost" size="sm" onClick={onClear}>
            Clear
          </Button>
        </div>
      ) : null}
    </div>
  );
}
