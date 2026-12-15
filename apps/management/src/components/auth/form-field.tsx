"use client";

import { useState, type ReactNode } from "react";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

interface AuthFormFieldProps<T extends FieldValues> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  /** "code" is a 6-digit one-time code: digits only, spaced out. */
  type?: "text" | "email" | "password" | "code";
  autoComplete?: string;
  inputMode?: React.HTMLAttributes<HTMLInputElement>["inputMode"];
  disabled?: boolean;
  readOnly?: boolean;
  autoFocus?: boolean;
  /** Shown on the label's line, right-aligned (e.g. "Forgot password?"). */
  aside?: ReactNode;
}

export function AuthFormField<T extends FieldValues>({ control, name, label, type = "text", aside, ...input }: AuthFormFieldProps<T>) {
  const [revealed, setRevealed] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const isPassword = type === "password";
  const isCode = type === "code";

  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem className="space-y-1">
          <div className="flex items-baseline justify-between gap-3">
            <FormLabel className="text-xs font-medium text-foreground">{label}</FormLabel>
            {aside}
          </div>
          <div className="relative">
            <FormControl>
              <Input
                {...field}
                {...input}
                type={isCode ? "text" : isPassword && revealed ? "text" : type}
                inputMode={isCode ? "numeric" : input.inputMode}
                autoComplete={isCode ? "one-time-code" : input.autoComplete}
                maxLength={isCode ? 6 : undefined}
                onChange={(event) => field.onChange(isCode ? event.target.value.replace(/\D/g, "").slice(0, 6) : event.target.value)}
                onKeyUp={isPassword ? (event) => setCapsLock(event.getModifierState("CapsLock")) : undefined}
                onBlur={() => {
                  setCapsLock(false);
                  field.onBlur();
                }}
                className={cn(
                  "h-9 rounded-md bg-background text-sm shadow-none",
                  isPassword && "pr-9",
                  isCode && "text-center font-mono text-base tracking-[0.5em]",
                  input.readOnly && "bg-muted text-muted-foreground",
                )}
              />
            </FormControl>
            {isPassword ? (
              <button
                type="button"
                onClick={() => setRevealed((v) => !v)}
                className="absolute inset-y-0 right-0 flex w-9 items-center justify-center rounded-r-md text-muted-foreground hover:text-foreground"
                aria-label={revealed ? "Hide password" : "Show password"}
              >
                {revealed ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
              </button>
            ) : null}
          </div>
          {capsLock ? <p className="text-xs text-amber-600 dark:text-amber-400">Caps Lock is on</p> : null}
          <FormMessage />
        </FormItem>
      )}
    />
  );
}

export function AuthSubmit({ loading, children }: { loading: boolean; children: React.ReactNode }) {
  return (
    <Button type="submit" disabled={loading} className="mt-1 h-9 w-full rounded-md text-sm font-medium shadow-none">
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
      {children}
    </Button>
  );
}
