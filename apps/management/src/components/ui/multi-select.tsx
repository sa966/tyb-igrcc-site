"use client";

import { useState, useMemo, useId } from "react";
import { X } from "lucide-react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

type MultiSelectOption = {
  id: string;
  name: string;
  subtitle?: string;
};

type MultiSelectProps = {
  label: string;
  selected: string[];
  onChange: (selected: string[]) => void;
  options: MultiSelectOption[];
  placeholder?: string;
  searchPlaceholder?: string;
  emptyMessage?: string;
  renderOption?: (option: MultiSelectOption) => React.ReactNode;
  renderSelected?: (option: MultiSelectOption) => React.ReactNode;
};

export function MultiSelect({
  label,
  selected,
  onChange,
  options,
  placeholder = "Select items...",
  searchPlaceholder = "Search...",
  emptyMessage,
  renderOption,
  renderSelected,
}: MultiSelectProps) {
  const selectId = useId();
  const [searchTerm, setSearchTerm] = useState("");

  const filteredOptions = useMemo(() => {
    const available = options.filter((option) => !selected.includes(option.id));
    if (!searchTerm.trim()) {
      return available;
    }
    const searchLower = searchTerm.toLowerCase();
    return available.filter(
      (option) =>
        option.name.toLowerCase().includes(searchLower) ||
        option.id.toLowerCase().includes(searchLower) ||
        option.subtitle?.toLowerCase().includes(searchLower)
    );
  }, [options, selected, searchTerm]);

  const handleSelect = (value: string) => {
    if (value && !selected.includes(value)) {
      onChange([...selected, value]);
      setSearchTerm("");
    }
  };

  const handleRemove = (value: string) => {
    onChange(selected.filter((id) => id !== value));
  };

  const defaultRenderOption = (option: MultiSelectOption) => (
    <div className="flex flex-col">
      <span className="font-semibold">{option.name}</span>
      {option.subtitle && (
        <span className="text-xs text-muted-foreground">{option.subtitle}</span>
      )}
    </div>
  );

  const defaultRenderSelected = (option: MultiSelectOption) => (
    <>
      <span>{option.name}</span>
      {option.subtitle && (
        <span className="text-muted-foreground">({option.subtitle})</span>
      )}
    </>
  );

  return (
    <div className="flex flex-col gap-2">
      <Label
        htmlFor={selectId}
        className="text-xs font-semibold text-muted-foreground"
      >
        {label}
      </Label>
      <div className="flex flex-col gap-2">
        <Select value="" onValueChange={handleSelect}>
          <SelectTrigger
            id={selectId}
            className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring"
          >
            <SelectValue placeholder={placeholder} />
          </SelectTrigger>
          <SelectContent
            enableSearch={true}
            searchPlaceholder={searchPlaceholder}
            searchValue={searchTerm}
            onSearchChange={setSearchTerm}
            className="max-h-[300px] rounded-md border border-border bg-card text-sm text-foreground shadow-md"
          >
            {filteredOptions.length === 0 ? (
              <div className="px-2 py-1.5 text-sm text-muted-foreground">
                {emptyMessage || (searchTerm ? "No items found" : "No items available")}
              </div>
            ) : (
              filteredOptions.map((option) => (
                <SelectItem key={option.id} value={option.id}>
                  {renderOption ? renderOption(option) : defaultRenderOption(option)}
                </SelectItem>
              ))
            )}
          </SelectContent>
        </Select>
        {selected.length > 0 && (
          <div className="flex flex-wrap gap-2 rounded-lg border border-primary/15 bg-muted p-2">
            {selected.map((id) => {
              const option = options.find((o) => o.id === id);
              if (!option) return null;
              return (
                <div
                  key={id}
                  className="flex items-center gap-1.5 rounded-full border border-primary/20 bg-card px-2.5 py-1 text-xs font-semibold text-foreground"
                >
                  {renderSelected ? renderSelected(option) : defaultRenderSelected(option)}
                  <button
                    type="button"
                    onClick={() => handleRemove(id)}
                    className="ml-1 rounded-md p-0.5 hover:bg-primary/10"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
