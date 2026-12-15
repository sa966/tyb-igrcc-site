"use client";

import { useState, useMemo, useId } from "react";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

type FormFieldProps = {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  type?: React.HTMLInputTypeAttribute;
  placeholder?: string;
  required?: boolean;
  helperText?: string;
  inputClassName?: string;
  disabled?: boolean;
};

export function FormField({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
  required,
  helperText,
  inputClassName,
  disabled,
}: FormFieldProps) {
  const fieldId = useId();
  
  return (
    <div className="flex flex-col gap-2">
      <Label
        htmlFor={fieldId}
        className="text-xs font-semibold text-foreground"
      >
        {label}
        {required && <span className="text-red-500 ml-1">*</span>}
      </Label>
      <Input
        id={fieldId}
        value={value}
        onChange={onChange}
        type={type}
        placeholder={placeholder}
        required={required}
        disabled={disabled}
        className={cn(
          "w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          inputClassName,
        )}
      />
      {helperText ? (
        <span className="text-[11px] text-muted-foreground">{helperText}</span>
      ) : null}
    </div>
  );
}

type TextareaFieldProps = {
  label: string;
  value: string;
  onChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
  placeholder?: string;
  required?: boolean;
  helperText?: string;
  rows?: number;
  disabled?: boolean;
};

export function TextareaField({
  label,
  value,
  onChange,
  placeholder,
  required,
  helperText,
  rows = 4,
  disabled,
}: TextareaFieldProps) {
  const fieldId = useId();
  
  return (
    <div className="flex flex-col gap-2">
      <Label
        htmlFor={fieldId}
        className="text-xs font-semibold text-foreground"
      >
        {label}
        {required && <span className="text-red-500 ml-1">*</span>}
      </Label>
      <textarea
        id={fieldId}
        value={value}
        onChange={onChange}
        rows={rows}
        required={required}
        placeholder={placeholder}
        disabled={disabled}
        className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring resize-none"
      />
      {helperText ? (
        <span className="text-[11px] text-muted-foreground">{helperText}</span>
      ) : null}
    </div>
  );
}

type CheckboxFieldProps = {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  description?: string;
};

export function CheckboxField({ 
  label, 
  checked, 
  onChange, 
  disabled,
  description,
}: CheckboxFieldProps) {
  const fieldId = useId();

  return (
    <div className="flex flex-col gap-1">
      <label
        htmlFor={fieldId}
        className={cn(
          "group flex items-center gap-3 rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition hover:bg-muted",
          disabled && "opacity-50 cursor-not-allowed"
        )}
      >
        <Checkbox
          id={fieldId}
          checked={checked}
          onCheckedChange={(value) => onChange(Boolean(value))}
          disabled={disabled}
          className="size-5"
        />
        <span className="text-sm font-medium text-foreground">{label}</span>
      </label>
      {description ? (
        <span className="ml-8 text-[11px] text-muted-foreground">{description}</span>
      ) : null}
    </div>
  );
}

type SelectFieldOption = {
  label: string;
  value: string;
};

type SelectFieldProps = {
  label: string;
  value?: string;
  onChange: (value: string) => void;
  options: SelectFieldOption[];
  placeholder?: string;
  disabled?: boolean;
  helperText?: string;
  enableSearch?: boolean;
  searchPlaceholder?: string;
  triggerClassName?: string;
  required?: boolean;
};

export function SelectField({
  label,
  value,
  onChange,
  options,
  placeholder = "Select",
  disabled,
  helperText,
  enableSearch,
  searchPlaceholder,
  triggerClassName,
  required,
}: SelectFieldProps) {
  const fieldId = useId();
  const [searchTerm, setSearchTerm] = useState("");
  
  const filteredOptions = useMemo(() => {
    const validOptions = options.filter((option) => option.value !== "");
    if (!enableSearch || !searchTerm.trim()) {
      return validOptions;
    }
    const searchLower = searchTerm.toLowerCase();
    return validOptions.filter(
      (option) =>
        option.label.toLowerCase().includes(searchLower) ||
        option.value.toLowerCase().includes(searchLower)
    );
  }, [options, searchTerm, enableSearch]);

  const shouldEnableSearch = enableSearch ?? options.length > 5;

  return (
    <div className="flex flex-col gap-2">
      <Label
        htmlFor={fieldId}
        className="text-xs font-semibold text-foreground"
      >
        {label}
        {required && <span className="text-red-500 ml-1">*</span>}
      </Label>
      <Select value={value} onValueChange={onChange} disabled={disabled}>
        <SelectTrigger
          id={fieldId}
          className={cn("h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm text-foreground focus:ring-ring", triggerClassName)}
        >
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent
          enableSearch={shouldEnableSearch}
          searchPlaceholder={searchPlaceholder || "Search..."}
          searchValue={searchTerm}
          onSearchChange={setSearchTerm}
          className="max-h-[300px] rounded-md border border-border bg-card text-sm text-foreground shadow-md"
        >
          {filteredOptions.length === 0 ? (
            <div className="px-2 py-1.5 text-sm text-muted-foreground">
              {searchTerm ? "No options found" : "No options available"}
            </div>
          ) : (
            filteredOptions.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))
          )}
        </SelectContent>
      </Select>
      {helperText ? (
        <span className="text-[11px] text-muted-foreground">{helperText}</span>
      ) : null}
    </div>
  );
}
