"use client";

import { ChevronDown, Download, FileSpreadsheet, FileText } from "lucide-react";

import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownLabel,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import { Button } from "@/components/ui/button";

export type ExportKind = "players" | "marshals";
export type ExportFormat = "csv" | "pdf";

const GROUPS: { kind: ExportKind; label: string }[] = [
  { kind: "players", label: "Players" },
  { kind: "marshals", label: "Marshals (with assigned holes)" },
];

/** One "Export" menu in place of four loose buttons: players and marshals, each as CSV or PDF. */
export function RegistrationsExportMenu({
  onExport,
  disabled,
}: {
  onExport: (kind: ExportKind, format: ExportFormat) => void;
  disabled?: boolean;
}) {
  return (
    <AppDropdown>
      <AppDropdownTrigger asChild>
        <Button type="button" variant="outline" disabled={disabled} className="gap-2">
          <Download className="h-4 w-4" aria-hidden />
          Export
          <ChevronDown className="h-4 w-4" aria-hidden />
        </Button>
      </AppDropdownTrigger>
      <AppDropdownContent align="end">
        {GROUPS.map((group, i) => (
          <div key={group.kind}>
            {i > 0 ? <AppDropdownSeparator /> : null}
            <AppDropdownLabel>{group.label}</AppDropdownLabel>
            <AppDropdownItem onSelect={() => onExport(group.kind, "csv")}>
              <FileSpreadsheet className="h-4 w-4" aria-hidden /> CSV spreadsheet
            </AppDropdownItem>
            <AppDropdownItem onSelect={() => onExport(group.kind, "pdf")}>
              <FileText className="h-4 w-4" aria-hidden /> PDF document
            </AppDropdownItem>
          </div>
        ))}
      </AppDropdownContent>
    </AppDropdown>
  );
}
